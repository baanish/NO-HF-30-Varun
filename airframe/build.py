import json
from pathlib import Path

import numpy as np
import trimesh as tm
from designs import D, FIN_SEAT
from hook_fairing import fairing
from scipy.interpolate import PchipInterpolator, RectBivariateSpline, griddata
from scipy.ndimage import gaussian_filter
from scipy.sparse import coo_matrix, eye
from scipy.sparse.linalg import spsolve
from shape import Lobe, Surf, clip
from wingtip import wingtip

here = Path(__file__).parent
raw = np.load(here / "raw.npz")
parts, rigs, sockets, geometry = {}, {}, {}, {}
closed_panels = {}
X, Y, Z = np.eye(3)


def source(k):
    v, f = raw[k + "|v"], raw[k + "|f"]
    return v, raw[k + "|n"] if k + "|n" in raw else np.zeros_like(v), np.zeros((len(v), 1)), f


def cut(m, a, h):
    return clip(*m, m[0] @ a - h)


def union(ms):
    v, n, x, f = zip(*ms)
    return (
        np.vstack(v),
        np.vstack(n),
        np.vstack(x),
        np.vstack([q + i for q, i in zip(f, np.cumsum([0] + [len(p) for p in v]))]),
    )


def rig(name, owner, pivot, axis, angle, kind):
    rigs[name] = dict(
        parent=owner,
        pivot=list(pivot),
        axis=list(axis / np.linalg.norm(axis)),
        angle=angle,
        kind=kind,
    )
    return name


def put(name, owner, m, material="Skin", hinge=None):
    assert name not in parts
    v, n, _, f = m
    a = np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1)
    f = f[a > 1e-10]
    u, inv = np.unique(f, return_inverse=True)
    assert len(f) > 0 and np.isfinite(v).all(), name
    geometry[name + "|v"] = v[u].astype("f")
    geometry[name + "|f"] = inv.reshape(-1, 3).astype("i")
    if np.all(np.linalg.norm(n[u], axis=1) > 0.1):
        geometry[name + "|n"] = n[u].astype("f")
    parts[name] = dict(owner=owner, material=material, hinge=hinge)


def metal(name, owner, ms, mat, hinge=None):
    a = tm.util.concatenate(ms)
    a.fix_normals(multibody=True)
    put(name, owner, (a.vertices, np.zeros_like(a.vertices), None, a.faces), mat, hinge)


def bar(p, q, r, k=16):
    return tm.creation.cylinder(radius=r, segment=np.array([p, q]), sections=k)


def plate(v, f):
    return tm.Trimesh(v, f, process=True)


def rim(m):
    v, n, x, f = m
    t = tm.Trimesh(v, f, process=True)
    e = t.edges[tm.grouping.group_rows(t.edges_sorted, require_count=1)]
    return t.vertices, t.faces, e


def extrude(m, delta):
    v, f, e = rim(m)
    w = v + delta
    k = len(v)
    walls = np.vstack([[a, b, b + k, b + k, a + k, a] for a, b in e]).reshape(-1, 3)
    return plate(np.vstack((v, w)), np.vstack((f, f[:, ::-1] + k, walls)))


def bay(m, tag, sg, s0, s1, y0, y1, top, owner):
    rest = []
    axis_z = -0.717 if tag == "N" else -0.663
    along = X if tag == "N" else X + 0.045 * Z
    offset = along[2] * axis_z
    def bias(v):
        return 0.018 * np.maximum(y1 - 0.13 - sg * v[:, 1], 0)

    for a, h in [(Z, -0.39), (along, s1 + offset), (-along, -s0 - offset), (sg * Y, y1), (-sg * Y, -y0)]:
        m, b = clip(*m, m[0] @ a - h + (bias(m[0]) if a[0] else 0))
        rest.append(b)
    v, f, e = rim(m)
    closed_panels["Gear_" + tag] = v[f].astype("f")
    roof = v.copy()
    roof[:, 2] = top(v)
    roof[:, 0] -= along[2] * (roof[:, 2] - v[:, 2])
    k = len(v)
    sides = np.vstack([[a, b, b + k, b + k, a + k, a] for a, b in e]).reshape(-1, 3)
    lining = plate(np.vstack((v, roof)), np.vstack((f + k, sides)))
    lining.fix_normals()
    if lining.face_normals[0, 2] > 0:
        lining.invert()
    put(
        "Well_" + tag,
        owner,
        (lining.vertices, np.zeros_like(lining.vertices), None, lining.faces),
        "Well",
    )
    lift = -0.0007 if tag == "N" else 0.012
    pivot = np.array([(s0 + s1) / 2, sg * (y1 - 0.00075), axis_z + lift])
    stations = ((4.56, 4.75), (5.02, 5.46)) if tag == "N" else ((8.77, 8.92), (7.36, 7.70))
    xs = 4.86 if tag == "N" else 8.70
    a, b = clip(*m, m[0] @ along - xs - offset - bias(m[0]))
    for j, section in enumerate([a, b] if tag == "N" else [b, a]):
        hname = ("Door_" if j == 0 else "Cover_") + tag
        rear = tag != "N" and j == 0
        rail = X + 0.098 * Z if rear else along
        hinge = rig(
            hname, owner, pivot, sg * rail, 112 if tag == "N" else 121, "door" if j == 0 else "cover"
        )
        door = extrude(section, 0.016 * (Z - along[2] * X))
        center = (door.bounds[0] + door.bounds[1]) / 2
        door.vertices[:, 0] -= 0.00035 * (door.vertices[:, 0] - center[0]) / door.extents[0]
        door.vertices[:, 1] = (door.vertices[:, 1] - center[1]) * 0.986 + center[1]
        if rear:
            door.vertices[:, 0] -= 0.002 * np.clip((door.vertices[:, 0] - s1 + 0.12) / 0.11, 0, 1)
        metal(hname + "_visible", owner, [door], "Skin", hinge)
        mounts, leaves = [], []
        for s in stations[j]:
            pin = pivot + (s - pivot[0]) * rail
            foot = pin - sg * 0.011 * Y
            hits, _, _ = door.ray.intersects_location([foot + 0.20 * Z], [-Z])
            seat = hits[hits[:, 2].argmax()]
            edge = bar(pin - 0.022 * rail, pin + 0.022 * rail, 0.00055)
            for end, group in [(pin + 0.022 * Z + sg * 0.001 * Y, mounts), (seat + 0.002 * Z, leaves)]:
                pad = bar(end - 0.032 * rail, end + 0.032 * rail, 0.003)
                group.append(tm.convex.convex_hull(np.vstack((edge.vertices, pad.vertices))))
        metal("Pivot_" + hname, owner, leaves, "Strut", hinge)
        metal("Hinge_" + hname, owner, mounts, "Strut")
    return union(rest)


def wheel(tag, owner, hinge, c, r, w):
    def lathe(profile):
        v = []
        f = []
        for i in range(40):
            a = i * np.pi / 20
            for j, (dx, h) in enumerate(profile):
                v.append(c + dx * w * Y + h * r * (X * np.sin(a) + Z * np.cos(a)))
                n = len(profile)
                k = i * n + j
                b = i * n + (j + 1) % n
                f.extend([[k, b, (b + n) % (40 * n)], [k, (b + n) % (40 * n), (k + n) % (40 * n)]])
        return plate(v, f)

    wh = rig("Wheel_" + tag, hinge, c, Y, 0, "spin")
    p = [
        (-0.5, 0.54),
        (-0.5, 0.79),
        (-0.45, 0.91),
        (-0.35, 0.97),
        (-0.22, 1),
        (-0.14, 1),
        (-0.13, 0.975),
        (-0.105, 0.975),
        (-0.10, 1),
    ]
    metal("Tyre_" + tag, owner, [lathe(p + [(-a, b) for a, b in p[::-1]])], "Rubber", wh)
    rims = [bar(c - 0.41 * w * Y, c + 0.41 * w * Y, r * 0.56, 32)]
    for sg in [-1, 1]:
        face = c + 0.41 * sg * w * Y
        rims.append(
            lathe([(sg * 0.39, 0.48), (sg * 0.51, 0.48), (sg * 0.51, 0.56), (sg * 0.39, 0.56)])
        )
        rims.append(bar(face, face + 0.11 * w * sg * Y, r * 0.19))
        for a in np.arange(6) * np.pi / 3:
            pos = face + 0.35 * r * (np.sin(a) * X + np.cos(a) * Z)
            rims.append(bar(pos, pos + 0.035 * w * sg * Y, 0.025 * r, 8))
    metal("Rim_" + tag, owner, rims, "Alloy", wh)


def gear(tag, sg):
    nose = tag == "N"
    owner = "Fuselage_F" if nose else "Fuselage"
    p = np.array([4.43, 0, -0.555] if nose else [9.05, 0.670 * sg, -0.16])
    rake = 6 if nose else 0
    c = np.array([p[0], 0, -1.80] if nose else [9.05, 1.245 * sg, -1.695])
    axis = -Y if nose else Y + sg * 0.435 * Z
    h = rig("Gear_" + tag, owner, p, axis, 97.3 + rake if nose else 90, "gear")
    r, w = (0.22, 0.115) if nose else (0.355, 0.219)
    c[2] = -2.02 + r
    c[0] += (c[2] - p[2]) * np.tan(np.radians(rake))
    end = c if nose else c - sg * 0.177 * Y
    q = end - p
    t = q / np.linalg.norm(q)
    extra = 0.215 if nose else 0.055
    piston = p + 0.55 * q - extra * t
    q = q - t * (extra / 0.584)
    s = 0.079 if nose else 0.098
    upper = [bar(p - 0.113 * Y, p + 0.113 * Y, s * 1.22), bar(p, p + q * 0.584, s, 24)]
    brace = 0.29 if nose else 0.39
    for u in [0.14, brace, 0.52, 0.57]:
        upper.append(bar(p + q * u, p + q * u + t * 0.032, s * 1.22))
    a = -X
    upper.extend(
        [
            bar(p + (brace - 0.01) * q, p + 0.485 * q + a * 0.144, 0.028),
            bar(p + 0.485 * q + a * 0.144, p + 0.574 * q, 0.028),
        ]
    )
    for u in [brace, 0.565]:
        upper.append(bar(p + u * q - Y * s * 1.32, p + u * q + Y * s * 1.32, 0.031))
    metal("Strut_" + tag, owner, upper, "Strut", h)
    ram = rig("Slider_" + tag, h, end, -t, 0, "suspension")
    metal("Piston_" + tag, owner, [bar(piston, end, s * 0.78, 24)], "Chrome", ram)
    seat = 0.35 * w
    if nose:
        fork = [bar(c - (0.128 + seat) * Y, c + (0.128 + seat) * Y, 0.053)]
        fork.append(bar(c, c - 0.12 * t, 0.063))
        for side, sign in [("L", -1), ("R", 1)]:
            wheel(tag + side, owner, ram, c + sign * 0.128 * Y, r, w)
    else:
        fork = [bar(c - sg * 0.183 * Y, c + sg * seat * Y, 0.053)]
        fork.extend([bar(end - 0.18 * t, end, 0.083), bar(end - 0.13 * t, end + 0.048 * a, 0.052)])
        wheel(tag, owner, ram, c, r, w)
    metal("Axle_" + tag, owner, fork, "Strut", ram)
    travel = 0.22 if nose else 0.29
    rigs[ram]["stroke_m"] = travel
    sockets["Cast_" + tag] = [owner, list(c + Z * (travel - r))]
    sockets["Bump_" + tag] = [owner, list(c + Z * (travel - r))]


def rear_skin(name, skin):
    for tag, sg in [("R", 1), ("L", -1)]:
        skin, nacelle = cut(skin, sg * Y, 0.20)
        put(name + "_" + tag, "Engine_" + tag, nacelle)
    put(name, "Tail", skin)


def fin_root(skin):
    height, slope = FIN_SEAT
    plane = Z + slope * X
    (v, n, x, f), _ = cut(skin, plane, height)
    depth = height - v @ plane
    rim_mask = abs(depth) < 1e-6
    assert v[rim_mask, 0].min() > 9.7
    blend = np.clip(1 - depth / 0.16, 0, 1) * (v[:, 0] > 9.5)
    blend = blend**2 * (3 - 2 * blend)
    v[:, 1] += 0.014 * np.tanh(v[:, 1] / 0.007) * blend
    shift = -0.028 * blend * np.clip((10.25 - v[:, 0]) / 0.18, 0, 1)
    v += shift[:, None] * (X - plane[0] * Z)
    edges = np.vstack([f[:, [i - 1, i]] for i in range(3)])
    edges = edges[rim_mask[edges].all(1)]
    ring, pairs = np.unique(edges, return_inverse=True)
    fit_fin_seat(v, n, ring, depth)
    cap = np.vstack((v[ring], v[ring] * [1, 0, 1]))
    a, b = pairs.reshape(-1, 2).T
    faces = np.column_stack((b, a, a + len(ring), a + len(ring), b + len(ring), b)).reshape(-1, 3)
    u, w, t = cap[faces].transpose(1, 0, 2)
    reverse = np.cross(w - u, t - u) @ plane < 0
    faces[reverse] = faces[reverse, ::-1]
    cap_normals = np.tile(n[ring], (2, 1))
    return union([(v, n, x, f), (cap, cap_normals, np.zeros((len(cap), 1)), faces)])


def fit_fin_seat(v, n, ring, depth):
    height, slope = FIN_SEAT
    plane = Z + slope * X
    base = union([source("fin_box0"), source("fin_fix1")])
    section, _ = cut(base, plane, height)
    profile = section[0][abs(section[0] @ plane - height) < 1e-6]
    profile = profile[profile[:, 1] > 0]
    profile = profile[profile[:, 0].argsort()]
    rim = v[ring][v[ring, 1] > 0]
    rim = rim[rim[:, 0].argsort()]
    active = (v[:, 0] > 10.0) & (depth < 0.15)
    x, y, _ = v[active].T
    d = depth[active]
    t = np.clip(1 - d / 0.15, 0, 1)
    weight = t * t * (3 - 2 * t)
    stretch = np.clip((x - 12.60) / (rim[-1, 0] - 12.60), 0, 1)
    shift = (profile[-1, 0] - rim[-1, 0] + 0.0006) * stretch**2
    target = np.interp(x + shift, *profile[:, :2].T) + 0.0018
    width = np.interp(x, *rim[:, :2].T)
    change = np.clip((x - 10) / 0.16, 0, 1) * (target / np.maximum(width, 0.018) - 1)
    v[active] += (t * shift)[:, None] * (X - slope * Z)
    v[active, 1] *= 1 + weight * change
    side = np.sign(y)
    normal = n[active].copy()
    normal[:, 2] -= 6 * t * (1 - t) / 0.15 * change * y * normal[:, 1]
    rear = np.clip((x - 12.8) / 0.22, 0, 1) * weight * np.clip(abs(y) / 0.014, 0, 1)
    normal += rear[:, None] * (np.column_stack((0.045 * side**2, side, 0.04 + 2 * d)) - normal)
    end = np.clip((0.107 - d) / 0.045, 0, 1) * np.clip((v[active, 0] - 13.14) / 0.035, 0, 1)
    flare = 0.0047 + d * (0.035 + 2 * d)
    v[active, 1] += side * np.maximum(0.88 * flare - abs(v[active, 1]), 0) * end
    blend = end * np.clip(abs(v[active, 1]) / flare, 0, 1)
    normal += blend[:, None] * (np.column_stack((0.095 * side**2, side, 0.044 + 3 * d)) - normal)
    n[active] = normal / np.linalg.norm(normal, axis=1, keepdims=True)


def coaming():
    rows = []
    for s, height, width in [
        (1.86, 0.304, 0.10),
        (2.05, 0.325, 0.31),
        (2.27, 0.337, 0.41),
        (2.52, 0.350, 0.49),
        (2.558, 0.374, 0.50),
        (2.942, 0.495, 0.55),
        (3.17, 0.566, 0.56),
        (3.24, 0.585, 0.56),
        (3.27, 0.591, 0.56),
    ]:
        section = [(0, height)]
        for span, drop in [(0.55, 0), (0.68, 0.012), (0.81, 0.070), (0.96, 0.193), (1, 0.25)]:
            section.append((span * width, max(0.266, height - drop)))
        section.append((width, min(0.305, section[-1][1] - 0.012)))
        outer = [(s, -y, z) for y, z in section[:0:-1]] + [(s, y, z) for y, z in section]
        inner = [(s, y * (1 - 0.003 / width), z - 0.003) for _, y, z in reversed(outer)]
        rows.append(outer + inner)
    shell = loft(rows)
    n = len(rows[0]) // 2
    ends = [loft([row[:n], row[n:][::-1]], loop=False) for row in (rows[0], rows[-1])]
    cover = tm.util.concatenate([shell, *ends])
    cover.merge_vertices()
    assert cover.is_watertight
    metal("Coaming", "Fuselage_F", [cover], "Rubber")


def fair_slivers(skin):
    v, n, _, f = skin
    edges = np.sort(f[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1)
    pairs, counts = np.unique(edges, axis=0, return_counts=True)
    free = (abs(v[:, 1]) > 0.18) & (v[:, 2] > -0.46)
    free[pairs[counts != 2].ravel()] = False
    free[v.argmax(0)] = free[v.argmin(0)] = False
    i = f.ravel()
    a = np.roll(f, 1, axis=1).ravel()
    b = np.roll(f, -1, axis=1).ravel()
    axis = v[b] - v[a]
    width = np.linalg.norm(axis, axis=1).clip(1e-9)
    t = np.sum((v[i] - v[a]) * axis, 1) / width**2
    valid = free[i] & (t > 0.1) & (t < 0.9) & (width > 0.018)
    i, a, b, t = i[valid], a[valid], b[valid], t[valid, None]
    normal = (n[i] + n[a] * (1 - t) + n[b] * t) * 0.5
    offset = v[i] - (v[a] * (1 - t) + v[b] * t)
    weight = np.clip(1 - 3 * np.linalg.norm(offset, axis=1) / width[valid], 0, 1)
    error = np.sum(normal * offset, 1)
    shift = np.bincount(i, weight * error, minlength=len(v))
    shift /= np.maximum(np.bincount(i, weight, minlength=len(v)), 1)
    v -= np.clip(shift[:, None], -0.0015, 0.0015) * n


def fair_lower_creases(pieces):
    def ease(x):
        t = np.clip(x, 0, 1)
        return t**2 * (3 - 2 * t)

    v, n, _, f = union(pieces)
    x, y, z = v.T
    weight = ease((0.56 - abs(x - 4.16)) / 0.29) * ease((0.29 - abs(z + 0.24)) / 0.175)
    weight *= ease((abs(y) - 0.58) / 0.13)
    corners = f[weight[f].max(1) > 0].ravel()
    points, index, shared = np.unique(v[corners], axis=0, return_index=True, return_inverse=True)
    normals = n[corners[index]]
    free = ease(abs(abs(points[:, 1]) - 0.85) / 0.12)
    direction = normals.copy()
    direction[:, 1] *= free
    direction -= (1 - free[:, None]) * (0.28 * X + 0.45 * Z)
    direction *= weight[corners[index], None]

    triangles = shared.reshape(-1, 3)
    rows = np.stack([np.roll(triangles, i, axis=1) for i in range(3)]).reshape(-1, 3)
    a, b, c = points[rows].transpose(1, 0, 2)
    t = np.sum((a - b) * (c - b), 1) / np.sum((c - b) ** 2, 1).clip(1e-14)
    altitude = a - b - t[:, None] * (c - b)
    target = normals[rows].mean(1) / np.linalg.norm(altitude, axis=1, keepdims=True).clip(1e-5)
    slopes = np.column_stack((np.ones_like(t), t - 1, -t)) * np.einsum("ijk,ik->ij", direction[rows], target)
    system = coo_matrix((slopes.ravel(), (np.arange(len(t)).repeat(3), rows.ravel()))).tocsr()
    error = np.sum(altitude * target, 1)
    shift = spsolve(system.T @ system + 36 * eye(len(points)), -system.T @ error)
    v[corners] += (direction * shift[:, None])[shared]

    x, y, z = v.T
    depth = z + 0.405 + 0.39 * (x - 4.30)
    weight = ease((0.60 - abs(x - 4.41)) / 0.24) * ease((0.185 - abs(depth)) / 0.102)
    weight *= ease((0.19 - abs(abs(y) - 0.83)) / 0.085)
    samples = np.flatnonzero(weight > 0)
    points, index, shared = np.unique(v[samples], axis=0, return_index=True, return_inverse=True)
    normals = n[samples[index]]
    blend = weight[samples[index]]
    smooth_normals(normals, points / [0.080, 0.055, 0.057], blend > 0, blend, linear=False)
    n[samples] = normals[shared.ravel()]
    for vertices, shading, *_ in pieces:
        vertices[:] = v[: len(vertices)]
        shading[:] = n[: len(vertices)]
        v = v[len(vertices) :]
        n = n[len(vertices) :]


def fair_bumps(pieces):
    points = np.vstack([m[0] for m in pieces])
    x, y, z = points.T
    patch = (x > 3.28) & (x < 5.13) & (y > 0.55) & (z > -0.61) & (z < 0.36)
    patch &= x < 4.94 - 0.51 * z
    station = np.arange(3.35, 5.13, 0.01)
    level = np.arange(-0.56, 0.34, 0.01)
    grid = np.meshgrid(station, level, indexing="ij")
    samples = points[patch][:, [0, 2]]
    height = griddata(samples, y[patch], tuple(grid))
    missing = ~np.isfinite(height)
    height[missing] = griddata(samples, y[patch], tuple(g[missing] for g in grid), method="nearest")
    profile = RectBivariateSpline(station, level, gaussian_filter(height, (16, 5), mode="nearest"))

    def taper(a, centre, radius, fade):
        t = np.clip((radius - abs(a - centre)) / fade, 0, 1)
        return t**2 * (3 - 2 * t), -6 * t * (1 - t) * np.sign(a - centre) / fade

    for v, n, _, _ in pieces[1:]:
        x, y, z = v.T
        mask = (abs(x - 4.38) < 0.55) & (abs(z - 0.02) < 0.20) & (abs(y) > 0.851)
        mask &= (x + 0.51 * z < 4.94) & (abs(n[:, 1]) > 0.52)
        s, w, h = v[mask].T
        a, da = taper(s, 4.38, 0.55, 0.27)
        b, db = taper(h, 0.02, 0.20, 0.10)
        a *= np.clip((abs(w) - 0.851) / 0.040, 0, 1)
        weight = a * b
        shift = profile.ev(s, h) - abs(w)
        v[mask, 1] += np.sign(w) * weight * shift
        normal = n[mask] / abs(n[mask, 1:2])
        normal[:, 0] -= weight * (profile.ev(s, h, dx=1) + normal[:, 0]) + da * b * shift
        normal[:, 2] -= weight * (profile.ev(s, h, dy=1) + normal[:, 2]) + a * db * shift
        n[mask] = normal / np.linalg.norm(normal, axis=1, keepdims=True)


def fair_shoulders(cheek):
    v, n, _, _ = cheek
    x, y, z = v.T
    y = abs(y)
    lip = D["lip"]
    offset = x - lip["s"] - lip["ky"] * (y - lip["y"]) - lip["kz"] * (z - lip["z"])
    outer = (y + z > 1.16) & (offset > 0.055) & (n[:, 0] > -0.3)
    samples = outer & (x < 6.39) & (y > 1.01) & (n[:, 1] * v[:, 1] + n[:, 2] > 0.8)
    weight = np.clip((offset - 0.055) / 0.075, 0, 1) * np.clip((6.22 - x) / 0.37, 0, 1)
    weight *= np.clip((y - 1.055) / 0.12, 0, 1) * np.clip((0.21 - abs(z - 0.09)) / 0.09, 0, 1)
    coords = np.column_stack((x / 0.16, (y - z) / 0.092))
    smooth_normals(n, coords, samples, weight)

    span = y - 1.078
    height = z - 0.151 + 0.24 * span
    depth = x - 4.975 - 0.40 * span
    weight = np.clip((0.21 - abs(span)) / 0.088, 0, 1)
    weight *= np.clip((0.093 - abs(depth)) / 0.05, 0, 1) * np.clip((0.095 - abs(height)) / 0.048, 0, 1)
    coords = np.column_stack((depth / 0.008, span / 0.026, height / 0.009))
    samples = (abs(span) < 0.32) & (abs(depth) < 0.14) & (abs(height) < 0.15)
    smooth_normals(n, coords, samples, weight, linear=False)


def smooth_normals(n, coords, samples, weight, linear=True):
    local = n[samples]
    for i in np.flatnonzero(samples & (weight > 0)):
        delta = coords[samples] - coords[i]
        w = np.exp(-0.25 * np.sum(delta**2, axis=1, keepdims=True))
        basis = np.column_stack((w, w * delta)) if linear else w
        smooth = np.linalg.lstsq(basis, w * local, rcond=None)[0][0]
        n[i] += weight[i] * (smooth - n[i])
        n[i] /= np.linalg.norm(n[i])


def intake_liners(skin, split):
    _, band = cut(skin, X, split - 0.04)
    band, _ = cut(band, X, split + 0.04)
    _, duct = cut(skin, X, 5.46)
    duct, _ = cut(duct, X, split - 0.05)
    for tag, sg in [("R", 1), ("L", -1)]:
        _, side = cut(band, sg * Y, 0.80)
        _, floor = cut(duct, sg * Y, 0.835)
        floor, _ = cut(floor, sg * Y, 0.865)
        (v, n, a, f), _ = cut(floor, Z, -0.54)
        floor = v, n, a, f[(n[f, 2] > 0.5).all(1)]
        v, n, _, f = union([side, floor])
        put(f"Cheek_{tag}_inside", "Cheek_" + tag, (v - 0.002 * n, n, None, f), "Rubber")


def shade_ducts(skin):
    v, n, _, f = skin
    x, y, z = v.T
    lip = D["lip"]
    end = lip["s"] + lip["depth"]
    inside = (x > end - 1.18) & (x < end + 0.02) & (abs(y) > 0.68)
    trunk = Lobe(D["trunk"], D["trunk_cols"], D["trunk_const"], 0.25)
    inside[inside] = trunk.field(x[inside], abs(y[inside]), z[inside]) < -0.035
    t = np.clip((x[inside] - end + 1.18) / 1.15, 0, 1)
    weight = np.zeros(len(v))
    weight[inside] = 0.89 * t**2 * (3 - 2 * t) / (1 + 1.65 * n[inside, 0].clip(0))
    local = f[inside[f].any(1)]
    a, b, c = v[local].transpose(1, 0, 2)
    face = np.cross(b - a, c - a)
    face /= np.linalg.norm(face, axis=1, keepdims=True).clip(1e-12)
    dot = np.einsum("ijk,ik->ij", n[local], face)
    limit = (dot - 0.025).clip(0) / (dot + face[:, :1]).clip(1e-6)
    np.minimum.at(weight, local, limit)
    normal = n[inside] - weight[inside, None] * (n[inside] + X)
    n[inside] = normal / np.linalg.norm(normal, axis=1, keepdims=True)


def airbrake(skin, tag, sg):
    owner = "Fuselage"
    name = "Airbrake_" + tag
    along = sg * Y
    planes = [
        (-Z, -0.26), (-X, -10.64), (X, 11.78), (-along, -0.44), (along, 0.936),
        (X + along, 12.56), (X - along, 11.26), (-X + along, -9.765),
    ]
    rest = []
    for direction, limit in planes:
        skin, outside = cut(skin, direction, limit)
        rest.append(outside)
    pivot = np.array([10.64, sg * 0.67, 0.533])
    rig(name, owner, pivot, -Y + sg * 0.45 * Z, 54, "airbrake")
    v, n, _, f = skin
    closed_panels[name] = v[f].astype("f")
    _, keep, index = np.unique(v.round(5), axis=0, return_index=True, return_inverse=True)
    v, n, f = v[keep], n[keep], index[f]
    f = f[(f != np.roll(f, 1, axis=1)).all(1)]
    panel = v.copy()
    panel[:, 0] += (11.21 - v[:, 0]) * 0.006
    panel[:, 1] += (sg * 0.688 - v[:, 1]) * 0.012
    put(name + "_visible", owner, (panel, n, None, f), "Skin", name)
    for surface, depth, part, hinge in [
        (panel, 0.017, "Back_", name),
        (v, 0.073, "Bay_", None),
    ]:
        a, faces, edges = rim((surface, None, None, f))
        b = a - depth * (Z + 0.45 * along)
        i = len(a)
        walls = np.vstack([[j, k, k + i, k + i, j + i, j] for j, k in edges]).reshape(-1, 3)
        lining = plate(np.vstack((a, b)), np.vstack((faces + i, walls)))
        lining.fix_normals()
        if (lining.face_normals[0, 2] > 0) == bool(hinge):
            lining.invert()
        put(part + name, owner, (lining.vertices, np.zeros_like(lining.vertices), None, lining.faces), "Well", hinge)
    return union(rest)


def body():
    m = fin_root(source("skin"))
    split = 6.48
    intake_liners(m, split)
    shade_ducts(m)
    m = bay(
        m,
        "N",
        1,
        4.20,
        6.13,
        -0.22,
        0.22,
        lambda v: -0.410 + 0.49 * np.clip((v[:, 0] - 4.79) / 0.38, 0, 1),
        "Fuselage_F",
    )
    for tag, sg in [("R", 1), ("L", -1)]:
        m = bay(m, tag, sg, 6.92, 9.30, 0.325, 1.102, lambda v: 0.245 + 0 * v[:, 0], "Fuselage")
    nose, m = cut(m, X, 1.4)
    put("Radome", "Nose", nose)
    front, m = cut(m, X, split)
    cheeks = {}
    for tag, sg in [("R", 1), ("L", -1)]:
        front, cheeks[tag] = cut(front, sg * Y, 0.85)
    pieces = [front, *cheeks.values()]
    fair_bumps(pieces)
    for piece in pieces:
        fair_slivers(piece)
    fair_lower_creases(pieces)
    for tag, cheek in cheeks.items():
        fair_shoulders(cheek)
        put("Cheek_" + tag, "Cheek_" + tag, cheek)
    put("Cockpit_shell", "Fuselage_F", front)
    mid, tail = cut(m, X, 11.86)
    for tag, sg in [("R", 1), ("L", -1)]:
        mid, inlet = cut(mid, sg * Y, 1.12)
        put("Intake_" + tag, "Intake_" + tag, inlet)
    for tag, sg in [("R", 1), ("L", -1)]:
        mid = airbrake(mid, tag, sg)
    put("Centre_shell", "Fuselage", mid)
    tail, _ = cut(tail, X, 13.26)
    rear_skin("Afterbody", tail)
    shroud(tail)
    coaming()
    for name in ["frame", "glass"]:
        fixed, move = cut(source(name), X + 0.45 * Z, 3.03 + 0.45 * 0.30 + 0.012)
        put("Screen_" + name, "Fuselage_F", fixed, "Glass" if name == "glass" else "Frame")
        put("Canopy_" + name, "Canopy", move, "Glass" if name == "glass" else "Frame", "Canopy")
        if name == "frame":
            for key, owner, part, hinge in [
                ("Screen_frame_inside", "Fuselage_F", fixed, None),
                ("Canopy_frame_inside", "Canopy", move, "Canopy"),
            ]:
                v, n, a, f = part
                v = v - 0.003 * n / np.linalg.norm(n, axis=1, keepdims=True)
                put(key, owner, (v, -n, a, f[:, ::-1]), "Frame", hinge)
    rig("Canopy", "Canopy", [5.52, 0, 0.97], Y, 36, "canopy")
    for sgn, tag in [(1, "R"), (-1, "L")]:
        sockets["Nozzle_" + tag] = ["Engine_" + tag, [13.7, 0.51 * sgn, 0]]
        for j, y in enumerate([2.05, 2.85]):
            w = Surf(D["surfaces"]["wing"])
            leading, trailing, _ = w.at(y)
            chord = trailing - leading
            station = leading + 0.47 * chord
            sockets[f"Pylon_{tag}{j + 1}"] = [
                ("WingInner_" if j == 0 else "WingOuter_") + tag,
                [
                    float(station - (0.30 if j else 0.0)),
                    y * sgn,
                    0.22 - 0.035 * y - 0.018 * chord,
                ],
            ]
    sockets["Centreline"] = ["Fuselage", [8.2, 0, -0.695]]
    sockets["Cockpit"] = ["Fuselage_F", [2.45, 0, 0.03]]


def capped_airfoil(section):
    v, f, edges = rim(section)
    centre = v[edges[:, 0]].mean(0)
    cap = np.column_stack((edges[:, ::-1], np.full(len(edges), len(v))))
    solid = plate(np.vstack((v, centre)), np.vstack((f, cap)))
    assert solid.is_volume and solid.euler_number == 2
    return solid


def canard(tag, sg, ext):
    span, gap = 1.360, 0.006
    sf = Surf(D["surfaces"]["canard"])
    height = sf.z0 + (span - sf.y0) * np.tan(sf.phi)
    pivot = np.array([5.5541, sg * span, height])
    axis = sg * Y
    blade = "Canard" + tag
    cheek = "Cheek" + tag
    whole = source("canard_whole" + ext)
    stub, _ = cut(whole, axis, span - gap)
    full_stub, moving = cut(whole, axis, span)
    metal("CanardStub" + tag, cheek, [capped_airfoil(stub)], "Skin")
    v, _, edges = rim(stub)
    centre = v[edges[:, 0]].mean(0)
    cap = np.column_stack((edges[:, ::-1], np.full(len(edges), len(v))))
    face = np.vstack((v, centre))
    seal = extrude((face, None, None, cap), (gap - 0.0003) * axis)
    end, _, rim_edges = rim(full_stub)
    profile = end[np.unique(rim_edges)]
    profile[:, 2] = np.minimum(profile[:, 2], face[:, 2].max())
    outer = seal.vertices @ axis > span - gap / 2
    seal.vertices[outer] = np.vstack((profile, profile.mean(0))) - 0.0003 * axis
    metal("CanardSeal" + tag, cheek, [seal], "Rubber")
    pin = bar(pivot - (gap + 0.001) * axis, pivot + 0.001 * axis, 0.012)
    metal("CanardPin" + tag, cheek, [pin], "Alloy")
    rig(blade, blade, pivot, axis, 35, "control")
    metal(blade + "_visible", blade, [capped_airfoil(moving)], "Skin", blade)


def surfaces():
    for k, sg in [("wing", 1), ("wing", -1), ("fin", 1)]:
        ext = "_m" if sg < 0 else ""
        tag = ("_L" if sg < 0 else "_R") if k == "wing" else ""
        sf = Surf(D["surfaces"][k])
        inner = "WingInner" + tag if tag else "FinBase"
        outer = "WingOuter" + tag if tag else "FinTop"
        box = source(k + "_box0" + ext)
        a, b = cut(box, sg * Y if tag else Z, 2.8 if tag else 1.80)
        if tag:
            v = a[0]
            weight = np.clip((6.70 - v[:, 0]) / 0.38, 0, 1)
            weight *= np.clip((1.64 - abs(v[:, 1])) / 0.32, 0, 1)
            weight *= np.clip((abs(v[:, 1]) - 1.19) / 0.13, 0, 1)
            v += weight[:, None] * (0.006 * Z - sg * 0.012 * Y)
        put(inner, inner, a)
        put(outer, outer, b)
        for i, owner in enumerate([inner, outer] if tag else [outer, inner]):
            fixed = source(f"{k}_fix{i}" + ext)
            if owner == "FinBase":
                v, _, a, f = fixed
                n = tm.Trimesh(v, f, process=False).vertex_normals.copy()
                n[:, 2] *= 0.055
                fixed = (v, n / np.linalg.norm(n, axis=1, keepdims=True), a, f)
            put("Trailing_" + owner, owner, fixed)
        a, b = cut(source("line_" + k + ext), sg * Y if tag else Z, 2.8 if tag else 1.8)
        material = "Seal" if tag else "Rubber"
        put("Seal_" + inner, inner, a, material)
        put("Seal_" + outer, outer, b, material)
        for i in range(3 if tag else 2):
            owner = inner if i == 0 else outer
            put(f"EndSeal_{i}_" + owner, owner, source(f"gasket_{k}{i}" + ext), material)
        for i, (t0, t1) in enumerate(sf.d["flaps"]):

            def point(t):
                leading, trailing, _ = sf.at(t)
                y, z = sf.world(t, 0)
                return np.array([leading + (trailing - leading) * sf.h + 0.018, sg * y, z])

            j = ("ElevonInner" if i == 0 else "ElevonOuter") + tag if tag else "Rudder"
            rig(j, j, point(t0), point(t1) - point(t0), 22 if tag else 25, "control")
            put(j + "_visible", j, source(f"{k}_flap{i}" + ext), "Skin", j)
        if tag:
            canard(tag, sg, ext)


def hook_shoe(end):
    sections = [
        (-0.088, 0.037, -0.088, -0.037, 0.037),
        (-0.065, 0.037, -0.065, -0.033, 0.040),
        (-0.040, 0.039, -0.040, -0.032, 0.044),
        (0.030, 0.040, 0.030, -0.029, 0.052),
        (0.074, 0.028, 0.048, -0.035, 0.059),
        (0.104, 0.002, 0.058, -0.048, 0.064),
        (0.11521, -0.033, 0.059, -0.062, 0.067),
        (0.11521, -0.061, 0.052, -0.075, 0.070),
        (0.10371, -0.0848, 0.041, -0.081, 0.071),
        (0.077, -0.097, 0.024, -0.081, 0.071),
        (0.042, -0.1008, 0.002, -0.079, 0.071),
        (-0.046, -0.1008, -0.046, -0.073, 0.071),
        (-0.082, -0.097, -0.082, -0.081, 0.062),
        (-0.091, -0.094, -0.091, -0.084, 0.058),
        (-0.094, -0.091, -0.094, -0.087, 0.054),
    ]
    angle = np.arange(32) * np.pi / 16
    c, s = np.cos(angle), np.sin(angle)
    rows = [
        end + np.column_stack((np.full_like(s, x), r * c, r * s))
        for x, r in [(-0.125, 0.038), (-0.121, 0.042), (-0.092, 0.042), (-0.088, 0.037)]
    ]
    profile = PchipInterpolator(np.arange(len(sections)), sections)
    for t in np.arange(0.2, len(sections) - 0.9, 0.2):
        x, z, u, w, width = profile(t)
        power = 2 + 8 * min(t / 2, 1)
        r = (abs(c) ** power + abs(s) ** power) ** (-1 / power)
        a = (1 + r * s) / 2
        rows.append(end + np.column_stack((u + (x - u) * a, width * c * r, w + (z - w) * a)))
    shoe = loft(rows)
    for row in (rows[0], rows[-1]):
        shoe += plate(row, [[0, i, i + 1] for i in range(1, len(row) - 1)])
    shoe.merge_vertices()
    shoe.fix_normals()
    assert shoe.is_volume
    return shoe


def hook():
    p = np.array([11.95, 0, -0.687])
    end = p + 2.22 * X
    h = rig("Hook", "Tail", p, Y, 52, "hook")
    brackets = [bar(p - 0.096 * Y, p + 0.096 * Y, 0.021)]
    for side in (-Y, Y):
        ear = p + 0.055 * side
        crown = p - 0.036 * X + 0.079 * Z + 0.055 * side
        cheeks = [bar(q, q + 0.024 * side, r, 32) for q, r in [(ear, 0.056), (crown, 0.073)]]
        brackets.extend(
            [
                tm.util.concatenate(cheeks).convex_hull,
                bar(ear + 0.024 * side, ear + 0.036 * side, 0.034, 6),
            ]
        )
    metal("Trunnion", "Tail", brackets, "Strut")
    eye = tm.creation.annulus(r_min=0.024, r_max=0.053, segment=[p - 0.049 * Y, p + 0.049 * Y])
    metal(
        "Hook_visible",
        "Tail",
        [
            eye,
            bar(p + 0.035 * X, end - 0.125 * X, 0.034, 32),
            bar(p + 0.031 * X, p + 0.34 * X, 0.048),
            bar(p + 0.335 * X, p + 0.365 * X, 0.051),
            hook_shoe(end),
            bar(end + 0.026 * X - 0.063 * Y, end + 0.026 * X + 0.063 * Y, 0.018, 32),
        ],
        "Alloy",
        h,
    )


def hook_fairing():
    from scipy.interpolate import PchipInterpolator

    sections = [
        (11.669, 0.159, -0.606, -0.604, -0.592, 0.076),
        (11.730, 0.165, -0.626, -0.623, -0.589, 0.081),
        (11.800, 0.177, -0.661, -0.654, -0.582, 0.091),
        (11.854, 0.187, -0.694, -0.601, -0.574, 0.101),
        (11.950, 0.194, -0.731, -0.591, -0.563, 0.107),
        (12.060, 0.192, -0.745, -0.601, -0.566, 0.097),
        (12.230, 0.171, -0.742, -0.613, -0.571, 0.064),
        (12.36, 0.154, -0.736, -0.605, -0.559, 0.061),
        (12.50, 0.145, -0.728, -0.600, -0.552, 0.049),
        (13.04, 0.141, -0.716, -0.589, -0.513, 0.047),
        (13.26, 0.141, -0.689, -0.575, -0.497, 0.047),
        (13.40, 0.142, -0.624, -0.556, -0.469, 0.046),
        (13.52, 0.145, -0.550, -0.540, -0.444, 0.044),
        (13.66, 0.145, -0.468, -0.465, -0.404, 0.044),
        (13.73, 0.141, -0.404, -0.402, -0.358, 0.044),
        (13.80, 0.138, -0.327, -0.325, -0.300, 0.044),
    ]
    s, *dims = np.array(sections).T
    profile = PchipInterpolator(s, np.array(dims).T)
    rows = []
    for station in np.r_[np.linspace(s[:-1], s[1:], 5, endpoint=False).T.ravel(), s[-1]]:
        width, lip, roof, top, slot = profile(station)
        side = [
            (slot - 0.008, roof),
            (slot, roof + 0.08 * (lip - roof)),
            (slot + 0.008, lip + 0.08 * (roof - lip)),
            (slot + 0.014, lip),
            (slot + 0.30 * (width - slot), lip),
            (slot + 0.49 * (width - slot), lip + 0.07 * (top - lip)),
            (slot + 0.65 * (width - slot), lip + 0.32 * (top - lip)),
            (slot + 0.78 * (width - slot), lip + 0.72 * (top - lip)),
            (width, top),
        ]
        rows.append([(station, y, z) for y, z in side + [(-y, z) for y, z in reversed(side)]])
    shell = loft(rows)
    for row in (rows[0], rows[-1]):
        centre = (row[0][0], 0, row[8][2] - 0.002)
        shell += plate(row + [centre], [[18, i, (i + 1) % 18] for i in range(18)])
    shell.merge_vertices()
    shell.fix_normals()
    assert shell.is_volume
    metal("Hook_fairing", "Tail", [shell], "Skin")


def loft(rows, loop=True):
    v = np.array(rows)
    m, n = v.shape[:2]
    f = []
    for i in range(m - 1):
        for j in range(n if loop else n - 1):
            a = i * n + j
            b = i * n + (j + 1) % n
            f.extend([[a, b, b + n], [a, b + n, a + n]])
    return plate(v.reshape(-1, 3), f)


def pylons():
    for side in "LR":
        point, rail = wingtip(side)
        owner = "WingOuter_" + side
        sockets[f"Pylon_{side}3"] = [owner, point]
        sockets[f"Station_{side}3"] = [owner, point]
        metal(f"Pylon_{side}3_visible", owner, [rail], "Skin")
    for name in ["Centreline", *(f"Pylon_{side}{i}" for side in "LR" for i in (1, 2))]:
        owner, point = sockets[name]
        centre = name == "Centreline"
        drop = 0.06 if centre else 0.12
        seat = np.array(point) - drop * Z
        sockets["Station_" + name.removeprefix("Pylon_")] = [owner, seat.tolist()]
        lug = 0.002 if centre else 0.018
        rows = []
        for s, width, rise in [
            (-0.72, 0.010, 0.83),
            (-0.66, 0.031, 0.40),
            (-0.55, 0.044, 0.04),
            (-0.50, 0.045, 0),
            (0.36, 0.045, 0),
            (0.48, 0.042, 0.08),
            (0.58, 0.026, 0.41),
            (0.65, 0.009, 0.82),
        ]:
            top = drop + 0.025 + 0.016 * s
            toe = drop * rise
            rail = toe - lug * (1 - rise)
            section = [
                (-0.83, toe),
                (-0.45, toe),
                (-0.31, rail),
                (0.31, rail),
                (0.45, toe),
                (0.83, toe),
                (1, toe + 0.009),
                (0.90, top - 0.42 * (top - toe)),
                (1, top - 0.28 * (top - toe)),
                (1, top),
                (-1, top),
                (-1, top - 0.28 * (top - toe)),
                (-0.90, top - 0.42 * (top - toe)),
                (-1, toe + 0.009),
            ]
            rows.append([seat + s * X + w * width * Y + h * Z for w, h in section])
        sides = loft(rows)
        caps = []
        for end in (rows[0], rows[-1]):
            ring = np.arange(len(end))
            cap = np.column_stack((ring, np.roll(ring, 1), np.full_like(ring, len(end))))
            caps.append(plate(np.vstack((end, np.mean(end, axis=0))), cap))
        shell = tm.util.concatenate([sides, *caps])
        shell.merge_vertices()
        assert shell.is_watertight
        metal(name + "_visible", owner, [shell], "Skin")


def shroud(tail):
    v = tail[0]
    idx = np.flatnonzero(np.abs(v[:, 0] - 13.26) < 1e-6)
    ring, first = np.unique(v[idx].round(8), axis=0, return_index=True)
    normals = tail[1][idx[first]]
    theta = np.arctan2(ring[:, 2], ring[:, 1])
    ang = np.linspace(-2.0, 2.0, 97)

    def arc(s, r):
        return np.array([np.full_like(ang, s), 0.51 + r * np.cos(ang), r * np.sin(ang)]).T

    lip = arc(13.703, 0.447)
    half = np.vstack(([13.703, 0, lip[0, 2]], lip, [13.703, 0, lip[-1, 2]]))
    dst = np.vstack((half, half[-2:0:-1] * [1, -1, 1]))
    phi = np.arctan2(dst[:, 2], dst[:, 1])
    angles = np.unique(np.r_[theta, phi])
    start = np.array([np.interp(angles, theta, col, period=2 * np.pi) for col in ring.T]).T
    end = np.array([np.interp(angles, phi, col, period=2 * np.pi) for col in dst.T]).T
    root = np.array([np.interp(angles, theta, col, period=2 * np.pi) for col in normals.T]).T
    rows = []
    for t in np.linspace(0, 1, 5):
        a = t * (0.35 + 0.65 * t)
        p = start * (1 - a) + end * a
        p[:, 0] = 13.26 + 0.443 * t
        rows.append(p)
    skin = loft(rows)
    skin.fix_normals()
    if np.sum(skin.face_normals[:, 2] * skin.triangles_center[:, 2]) < 0:
        skin.invert()
    v = skin.vertices
    t = ((v[:, 0] - 13.26) / 0.443)[:, None]
    angle = np.arctan2(v[:, 2], v[:, 1])

    def section(a):
        start_at, end_at = [
            np.stack([np.interp(a, angles, col, period=2 * np.pi) for col in row.T], 1)
            for row in (start, end)
        ]
        return start_at, end_at

    a, b = section(angle)
    forward = (b - a) * (0.35 + 1.30 * t)
    forward[:, 0] = 0.443
    before, after = section(angle - 0.04), section(angle + 0.04)
    blend = t * (0.35 + 0.65 * t)
    along = (after[0] - before[0]) * (1 - blend) + (after[1] - before[1]) * blend
    n = np.cross(along, forward)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    match = np.stack([np.interp(angle, angles, col, period=2 * np.pi) for col in root.T], 1)
    fade = np.minimum(t * 2, 1)
    rear_skin("Aft_skin", (v, n * fade + match * (1 - fade), np.zeros((len(v), 1)), skin.faces))
    ang = np.linspace(-np.pi, np.pi, 129)[:-1]
    for sg, tag in [(1, "R"), (-1, "L")]:
        sleeve = loft(
            [q * [1, sg, 1] for q in [arc(13.703, 0.447), arc(13.705, 0.439), arc(13.66, 0.434)]]
        )
        if sg < 0:
            sleeve.invert()
        put(
            "Collar_" + tag,
            "Engine_" + tag,
            (sleeve.vertices, np.zeros_like(sleeve.vertices), None, sleeve.faces),
            "Seal",
        )

    def bridge(s, r, h):
        u = np.linspace(-1, 1, 17)
        z = r * np.sin(u * np.arcsin(h / r))
        y = 0.51 - np.sqrt(r * r - z * z)
        side = np.array([0 * u + s, y, z]).T
        top = np.array([0 * u + s, -u * y[-1], 0 * u + h]).T
        return np.vstack((side[:-1], top[:-1], side[:-1] * [1, -1, -1], top[:-1] * [1, -1, -1]))

    rows = [bridge(13.703, 0.447, lip[-1, 2])]
    for s in [
        13.74,
        13.765,
        13.81,
        13.86,
        13.91,
        13.936,
        13.942,
        13.99,
        14.04,
        14.09,
        14.13,
        14.14,
    ]:
        r = np.interp(s, [13.703, 13.765, 14.14], [0.447, 0.448, 0.437])
        h = np.interp(s, [13.703, 13.77, 14.13, 14.14], [lip[-1, 2], 0.36, 0.064, 0.056])
        rows.append(bridge(s, r, h))
    metal("Beavertail", "Tail", [loft(rows[:7]), loft(rows[7:])], "Skin")
    metal("Outlet_seam", "Tail", [loft(rows[6:8])], "Seal")
    a = np.arange(64) * np.pi / 32 - np.pi / 4

    def hole(s, r):
        return np.array([a * 0 + s, r * np.cos(a), r * np.sin(a)]).T

    metal("Outlet_panel", "Tail", [loft([rows[-1], hole(14.14, 0.041)])], "Skin")
    metal(
        "Fuel_dump",
        "Tail",
        [
            loft([hole(14.14, 0.041), hole(14.146, 0.036), hole(14.146, 0.03), hole(14.04, 0.03)]),
            bar(14.033 * X, 14.045 * X, 0.031, 24),
        ],
        "Exhaust",
    )


def exhaust():
    for tag, sg in [("L", -1), ("R", 1)]:
        c = np.array([13.7, 0.51 * sg, 0])
        owner = "Engine_" + tag
        a = np.arange(64) * np.pi / 32

        def loop(x, r):
            return c + np.array([0 * a + x, r * np.cos(a), r * np.sin(a)]).T

        ring = loft([loop(-0.10, 0.422), loop(0.015, 0.438), loop(0.064, 0.440), loop(0.064, 0.405)])
        metal("Petals_" + tag, owner, [ring], "Exhaust")
        for i in range(32):
            angle = i * np.pi / 16
            seal = i % 2
            radial = np.cos(angle) * Y + np.sin(angle) * Z
            root = 0.440 - 0.020 * seal
            tip = root - 0.093
            pivot = c + 0.065 * X + root * radial
            key = rig(f"Petal_{tag}{i:02}", owner, pivot, np.cross(X, radial), 12, "petal")
            width = np.pi / 16 * (0.48 if seal else 0.98)
            arc = angle + np.linspace(-width, width, 5)[:, None]
            rays = np.cos(arc) * Y + np.sin(arc) * Z
            rows = [
                c + x * X + r * rays
                for x, r in [
                    (0.065, root), (0.408, tip + 0.006), (0.430, tip),
                    (0.430, tip - 0.009), (0.065, root - 0.009),
                ]
            ]
            blade = loft([*rows, rows[0]], False)
            sides = [plate(np.array(rows)[:, j], [[0, 1, 4], [1, 3, 4], [1, 2, 3]]) for j in (0, -1)]
            blade = tm.util.concatenate([blade, *sides])
            blade.merge_vertices()
            assert blade.is_watertight
            metal(key + "_visible", owner, [blade], "Exhaust" if not seal else "Seal", key)
        liner = loft(
            [
                loop(x, r)
                for x, r in [
                    (0.062, 0.405),
                    (-0.10, 0.404),
                    (-0.30, 0.39),
                    (-0.31, 0.32),
                    (-0.28, 0.30),
                    (-0.32, 0.27),
                ]
            ]
        )
        metal(
            "Throat_" + tag,
            "Engine_" + tag,
            [liner, bar(c - 0.36 * X, c - 0.32 * X, 0.398, 64)],
            "Seal",
        )


def formation_strips(tag, sg):
    for section, centre, length, across, outward in [
        ("Cheek_" + tag, [4.54, sg * 0.86, 0.064], 0.56, Z, sg * Y),
        ("FinBase", [11.22, 0, 1.426], 0.61, Z, sg * Y),
        ("WingOuter_" + tag, [10.02, sg * 4.12, 0.077], 0.52, Y, Z),
    ]:
        v = geometry[section + "|v"]
        f = geometry[section + "|f"]
        m = v, np.zeros_like(v), np.zeros((len(v), 1)), f
        for a, radius in [(X, length / 2), (-X, length / 2), (across, 0.021), (-across, 0.021), (-outward, 0)]:
            m, _ = cut(m, a, a @ centre + radius)
        v, n, _, f = m
        name = "Fin_" + tag if section == "FinBase" else section
        put("Strip_" + name, section, (v + 0.0015 * outward, n, None, f), "Strip")


body()
surfaces()
for tag, sg in [("N", 1), ("R", 1), ("L", -1)]:
    gear(tag, sg)
hook()
hook_fairing()
exhaust()
pylons()
for tag, sg in [("R", 1), ("L", -1)]:
    formation_strips(tag, sg)
spec = dict(parts=parts, rigs=rigs, sockets=sockets)
fairing(geometry, spec)
np.savez_compressed(here / "closed_panels.npz", **closed_panels)
np.savez(here / "airframe.npz", **geometry)
(here / "rig.json").write_text(json.dumps(spec, indent=2))
print(
    len(parts),
    "meshes",
    len(rigs),
    "rigs",
    sum(len(f) for k, f in geometry.items() if k.endswith("|f")),
    "triangles",
)
