"""One conformal fuel cell spanning the spine between the cockpit and fin."""

import json
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image, ImageDraw
from scipy.interpolate import CubicSpline
from scipy.ndimage import maximum_filter
from trimesh.ray.ray_pyembree import RayMeshIntersector

base = Path(__file__).parent


def ease(x):
    t = np.clip(x, 0, 1)
    return t**3 * (10 - 15 * t + 6 * t**2)


def back():
    data = np.load(base / "airframe.npz")
    names = ["Cockpit_shell", "Cheek_R", "Centre_shell", "Intake_R", "WingInner_R"]
    body = trimesh.util.concatenate([
        trimesh.Trimesh(data[key + "|v"], data[key + "|f"], process=False) for key in names
    ])
    y = np.linspace(-1.275, 1.275, 113)
    span = np.abs(y)
    u = span / span.max()
    start = 6.19 + 0.22 * u**3
    end = 9.605 - 0.18 * u**3
    x = np.linspace(start, end, 90)
    y = np.broadcast_to(y, x.shape)
    origin = np.column_stack((x.ravel(), np.abs(y).ravel(), np.full(x.size, 2)))
    ray = RayMeshIntersector(body)
    hit, index, _ = ray.intersects_location(origin, np.tile([0., 0., -1.], (x.size, 1)), multiple_hits=False)
    assert len(index) == x.size and hit[:, 2].min() > 0.15
    z = hit[index.argsort(), 2].reshape(x.shape)
    profile = CubicSpline(
        [0, 0.20, 0.40, 0.62, 0.82, 0.95, 1.06, 1.16, 1.235, 1.275],
        [0.076, 0.094, 0.153, 0.196, 0.211, 0.199, 0.151, 0.064, 0.009, 0],
        bc_type="clamped",
    )
    rise = profile(span) * ease((x - start) / 0.97) * ease((end - x) / 1.07)
    return x, y, z, rise


def shell(x, y, z, rise):
    height = np.vstack([(z - 0.006).ravel(), (z + rise - 0.0015).ravel()])
    vertices = np.column_stack((np.tile(x.ravel(), 2), np.tile(y.ravel(), 2), height.ravel()))
    grid = np.arange(x.size).reshape(x.shape)
    a = grid[:-1, :-1].ravel()
    b = a + x.shape[1]
    front = np.vstack((np.c_[a, a + 1, b], np.c_[b, a + 1, b + 1]))
    border = np.r_[grid[0, :-1], grid[:-1, -1], grid[-1, :0:-1], grid[:0:-1, 0]]
    next_point = np.roll(border, -1)
    sides = np.vstack((np.c_[next_point, border, border + x.size], np.c_[next_point, border + x.size, next_point + x.size]))
    faces = np.vstack((front, front[:, ::-1] + x.size, sides))
    body = trimesh.Trimesh(vertices, faces, process=False)
    assert body.is_volume
    return body


def hit_hulls(x, y, upper):
    i, j = np.ix_([13, 17, 22, 29, 42, 52, 62, 69, 74], [63, 66, 70, 74, 80, 84, 89, 94, 100, 105])
    s, span = x[i, j], y[i, j]
    floor = 0.641 - 0.66 * (span - 0.64) - 0.010 * (s - 7.94)
    roof = np.minimum(upper[i, j] - 0.026, floor + 0.074)
    inside = roof > floor
    for side, sign in (("L", -1), ("R", 1)):
        points = np.vstack([
            np.c_[s[inside], sign * span[inside], z[inside]] for z in (floor, roof)
        ])
        yield "Hull_FuelTank_" + side, trimesh.convex.convex_hull(points)


def tank_uv(faces, shape, mapped, parts):
    occupied = Image.new("1", (4096, 4096))
    draw = ImageDraw.Draw(occupied)
    for key, part in parts.items():
        if key == "FuelTank" or (part["material"] != "Skin" and key != "Canopy_frame"):
            continue
        uv = mapped[key + "|uv"] * [4096, -4096] + [0, 4096]
        for tri in uv.astype(int):
            draw.polygon(tri.ravel().tolist(), 1)

    width, height, margin = 172, 128, 21
    free = ~maximum_filter(np.asarray(occupied), (height + margin * 2, width + margin * 2), mode="constant", cval=True)
    origins = []
    for _ in range(17):
        row, col = np.unravel_index(free.argmax(), free.shape)
        assert free[row, col], "No free atlas space for tank"
        origins.append([col - width // 2, 4096 - row - height // 2])
        free[row:row + height + margin, max(0, col - width - margin):col + width + margin] = False

    count = np.prod(shape)
    grid = np.stack(np.unravel_index(faces % count, shape), axis=-1)
    outer = (faces >= count).all(axis=1)
    extent = np.array(shape) - 1
    unit = grid / extent
    uv = origins[-1] + unit * [width - 8, height - 8] + 4
    border = (faces >= count) & ~outer[:, None]
    uv[border] += (unit[border] - 0.5) * 6
    tile_size = np.ceil(extent / 4).astype(int)
    tile = grid[outer].min(axis=1) // tile_size
    local = grid[outer] / tile_size - tile[:, None]
    uv[outer] = np.asarray(origins)[tile @ [4, 1], None] + local * [width, height]
    return (uv / 4096).astype("f")


def build():
    x, y, z, rise = back()
    skin = shell(x, y, z, rise)
    depth = np.maximum(rise - 0.0115, 0)
    capacity = np.trapezoid(np.trapezoid(depth, x, axis=0), y[0])
    print(round(capacity * 1000, 1), "litres inside")
    spec = json.loads((base / "rig.json").read_text())
    mapped = dict(np.load(base / "mapped.npz"))
    proxies = dict(np.load(base / "proxies.npz"))
    spec["parts"]["FuelTank"] = dict(owner="Fuselage", material="Skin", hinge=None, option="FuelTank", node="Fuselage")
    mapped["FuelTank|v"] = skin.vertices.astype("f")
    mapped["FuelTank|f"] = skin.faces.astype("i")
    mapped["FuelTank|uv"] = tank_uv(skin.faces, x.shape, mapped, spec["parts"])
    for key, hull in hit_hulls(x, y, z + rise - 0.0015):
        proxies[key + "|v"] = hull.vertices
        proxies[key + "|f"] = hull.faces
    np.savez_compressed(base / "mapped.npz", **mapped)
    np.savez_compressed(base / "proxies.npz", **proxies)
    np.savez_compressed(base / "airframe.npz", **{k: v for k, v in mapped.items() if not k.endswith("|uv")})
    (base / "rig.json").write_text(json.dumps(spec, indent=2))


if __name__ == "__main__":
    build()
