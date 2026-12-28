"""Moving nozzle and wheel maps. Chart dimensions are in millimetres."""

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter


def edge(d, width=1.0):
    t = np.clip(0.5 + d / (2 * width), 0, 1)
    return t * t * (3 - 2 * t)


def mix(base, tint, weight):
    return base + (np.asarray(tint) - base) * weight[..., None]


def grain(shape, seed):
    rng = np.random.default_rng(seed)

    def field(along, across):
        a = gaussian_filter(rng.standard_normal(shape), (along, across))
        return a / a.std()

    return field(0.45, 0.45), field(16, 1.2), field(20, 9)


def petal(x, y, face):
    t = np.clip(y / 365, 0, 1)
    lateral = abs(x) * (1 - t * 0.206)
    margin = (76 - abs(x)) * (1 - t * 0.206)
    fine, brush, cloud = grain(x.shape, {"outside": 74, "inside": 38, "seal": 81}[face])
    scale = 3.2 * fine + 3.6 * brush + 3 * cloud
    height = 0.04 * fine + 0.07 * brush
    if face == "seal":
        rgb = np.full((*x.shape, 3), (44, 40, 41), float)
        rgb = mix(rgb, (87, 80, 76), t * 0.82)
        return rgb + scale[..., None] * 0.55, height, 0.32 + 0.05 * brush, 0.29 + 0.04 * cloud
    if face == "inside":
        ash = edge(y + 13 * cloud + 5 * brush - 220, 160)
        rgb = np.full((*x.shape, 3), (32, 29, 29), float)
        rgb = mix(rgb, (146, 123, 105), ash * (1 - 0.32 * edge(12 - margin, 15)))
        return rgb + scale[..., None], height, 0.12 + 0.04 * brush, 0.22 + 0.055 * cloud
    heat = y + 10 * cloud + 4 * brush
    bead = edge(6 - abs(lateral - 38), 4) * edge(131 - abs(y - 176), 14)
    height += 1.6 * bead - 0.85 * edge(8 - margin, 3)
    temper = edge(heat - 205, 104)
    contact = edge(5 - margin + 0.8 * fine, 3)
    lip = edge(y - 345 + 2 * cloud + 1.2 * fine, 8) * edge(brush + cloud - 1.5)
    rgb = np.full((*x.shape, 3), (121, 98, 82), float)
    rgb = mix(rgb, (71, 73, 84), temper)
    rgb = mix(rgb, (146, 143, 137), 0.46 * contact + 0.39 * lip)
    rub = 0.12 * bead + 0.19 * contact + 0.08 * lip
    soot = 0.47 * edge(43 - y, 72) + 0.18 * edge(14 - margin, 13)
    rgb = (rgb + scale[..., None]) * (1 - soot[..., None])
    metal = 0.77 + rub + 0.045 * brush - soot - 0.14 * temper
    gloss = 0.49 + rub + 0.045 * cloud + 0.025 * brush - 0.58 * soot - 0.14 * temper
    return rgb, height, metal, gloss


def rim(x, y):
    r = np.hypot(x, y)
    phase = np.arctan2(x, y) % (np.pi / 3)
    angle = phase - np.pi / 6
    along = r * np.cos(angle)
    across = r * np.sin(angle)
    wall = 36 * (1 - (((along - 120) / 36) ** 4 + (across / (0.35 * along - 6).clip(1)) ** 4) ** 0.25)
    well = edge(wall, 6)
    bolt_angle = np.minimum(phase, np.pi / 3 - phase)
    boss = np.hypot(r * np.cos(bolt_angle) - 124.25, r * np.sin(bolt_angle))
    bolt = edge(10 - boss, 3)
    cap = edge(68 - r, 3)
    lip = edge(r - 170, 4)
    bright = edge(3 - abs(r - 194), 4)
    fine, _, dirt = grain(r.shape, 91)
    flecks = gaussian_filter(fine, 1.7)
    flecks /= flecks.std()
    dust = np.clip(0.42 + 0.21 * dirt + 0.08 * flecks + 0.19 * well - 0.28 * lip, 0, 1)
    rgb = np.full((*r.shape, 3), (191, 189, 183), float)
    floor = edge(wall - 7, 14)
    rgb = mix(rgb, (84, 81, 78), edge(wall + 1, 4))
    rgb = mix(rgb, (133, 128, 124), floor * np.clip(1 - across / 42, 0.18, 1))
    rgb = mix(rgb, (99, 101, 102), bolt)
    rgb = mix(rgb, (91, 105, 114), cap)
    rgb = mix(rgb, (207, 210, 208), bright)
    rub = edge(4 - abs(r - 178), 3)
    rgb = mix(rgb, (108, 108, 104), 0.34 * rub)
    rgb = mix(rgb, (99, 91, 81), 0.49 * dust)
    rgb += (7 * fine + 5.5 * flecks + 5 * dirt + 4 * np.sin(1.25 * r))[..., None]
    depth = -12 * well - 3 * floor - 3.5 * edge(15 - boss, 3) + 3 * bolt
    depth += 4 * edge(59 - r, 7) + 3.5 * edge(4 - abs(r - 193), 4)
    depth -= 3.2 * edge(6 - abs(r - 165), 5) + 2.2 * rub
    depth += 0.08 * fine + 0.09 * flecks
    metal = 0.03 + 0.83 * bolt + 0.32 * cap + 0.32 * lip + 0.39 * bright
    gloss = 0.75 - 0.3 * dust - 0.31 * well + 0.18 * bright + 0.06 * dirt + 0.04 * flecks
    return rgb, depth, metal, gloss


def tyre(x, y):
    d = abs(y)
    tread = edge(87 - d, 36)
    bead = edge(4 - abs(d - 250), 5)
    shoulder = edge(3 - abs(d - 149), 4)
    groove = edge(5 - abs(d - 26), 3) + edge(4 - abs(d - 54), 3)
    fine, _, dirt = grain(x.shape, 55)
    scrub = edge(65 - d, 31) * (0.65 + 0.16 * dirt)
    rgb = np.full((*x.shape, 3), (40, 40, 41), float)
    rgb = mix(rgb, (88, 81, 71), scrub)
    rgb = mix(rgb, (32, 32, 33), groove)
    rgb += (3.2 * fine + 2 * dirt + 4 * bead)[..., None]
    bulge = np.clip((d - 145) / 125, 0, 1)
    depth = 11 * np.sin(np.pi * bulge) + 1.7 * bead + 0.9 * shoulder - 4.1 * groove
    depth += 0.08 * fine
    gloss = 0.56 + 0.12 * tread - 0.24 * scrub - 0.25 * groove + 0.04 * dirt
    return rgb, depth, np.zeros_like(d), gloss


def map_thin_edges(uv):
    """Give edge-on faces a one-texel strip so the normal map has a tangent."""
    thin = np.abs(np.linalg.det(np.diff(uv, axis=1))) < 0.01
    rows = np.flatnonzero(thin)
    edges = np.roll(uv[thin], -1, axis=1) - uv[thin]
    longest = np.linalg.norm(edges, axis=2).argmax(axis=1)
    direction = edges[np.arange(len(rows)), longest]
    normal = np.stack((-direction[:, 1], direction[:, 0]), axis=1)
    uv[rows, (longest + 2) % 3] += normal / np.linalg.norm(normal, axis=1, keepdims=True)


def bake(mesh, rigs, out):
    width = height = 1024
    atlas = np.zeros((height, width, 10), float)
    mapping = {}

    def chart(start, end, centre, scale, draw, *args, top=0):
        j, i = np.mgrid[top:top + 512, start:end]
        c, depth, metallic, gloss = draw((i + 0.5 - centre[0]) / scale, (j + 0.5 - centre[1]) / scale, *args)
        dy, dx = np.gradient(depth * scale)
        normal = np.stack((-dx, dy, np.ones_like(dx)), axis=2)
        normal /= np.linalg.norm(normal, axis=2, keepdims=True)
        block = atlas[top:top + 512, start:end]
        block[:, :, :3] = c
        block[:, :, 3:6] = (normal + 1) * 127.5
        block[:, :, 6:9] = metallic[:, :, None] * 255
        block[:, :, 9] = gloss * 255

        def uv(x, y):
            return np.stack((x * scale + centre[0], height - y * scale - centre[1]), -1)

        return uv

    outside = chart(0, 208, (104, 37), 1.2, petal, "outside")
    inside = chart(208, 416, (312, 37), 1.2, petal, "inside")
    seals = chart(416, 512, (456, 73), 1, petal, "seal")

    hub = chart(512, 1024, (768, 256), 1.16, rim)
    casing = chart(0, 1024, (512, 768), 0.88, tyre, top=512)

    for wheel in ("L", "R", "NL", "NR"):
        radius, tyre_width = (220, 115) if wheel.startswith("N") else (355, 219)
        pivot = rigs["Wheel_" + wheel]["pivot"]
        name = "Rim_" + wheel
        xyz = (mesh[name + "|v"][mesh[name + "|f"]] - pivot) * (355000 / radius)
        mapping[name] = hub(xyz[:, :, 0], xyz[:, :, 2])
        name = "Tyre_" + wheel
        x, y, z = np.moveaxis(mesh[name + "|v"][mesh[name + "|f"]] - pivot, 2, 0)
        angle = np.unwrap(np.arctan2(x, z), axis=1)
        angle -= np.pi * np.floor(angle.mean(axis=1, keepdims=True) / np.pi)
        radial = np.hypot(x, z) * (355000 / radius)
        distance = abs(y) * (219000 / tyre_width) + np.maximum(344 - radial, 0)
        mapping[name] = casing((angle - np.pi / 2) * 355, np.copysign(distance, y))

    tips = atlas[:28, :512]
    fine, brush, cloud = grain(tips.shape[:2], 83)
    wear = edge(0.65 * brush + cloud + 0.22 * fine - 1.65, 0.85)
    tips[:, :, :3] = mix((62, 55, 52), (148, 138, 123), wear) + (3 * fine + 4 * brush + 5 * cloud)[..., None]
    tips[:, :, 3:6] = (128, 128, 255)
    tips[:, :, 6:9] = (0.34 + 0.5 * wear[..., None]) * 255
    tips[:, :, 9] = (0.26 + 0.29 * wear + 0.04 * brush) * 255

    for side, sign in (("L", -1), ("R", 1)):
        for i in range(32):
            name = f"Petal_{side}{i:02}_visible"
            xyz = mesh[name + "|v"][mesh[name + "|f"]].astype(float)
            a = np.arctan2(xyz[:, :, 2], xyz[:, :, 1] - sign * 0.51) - i * np.pi / 16
            angle = (a + np.pi) % (2 * np.pi) - np.pi
            y = 1000 * (xyz[:, :, 0] - 13.765)
            if i % 2:
                uv = seals(280 * angle, y)
            else:
                x = 76 * angle / (0.98 * np.pi / 16)
                uv = outside(x, y)
                inner = (mesh[name + "|f"] >= 15).all(axis=1)
                uv[inner] = inside(x[inner], y[inner])
            tip = (y > 364).all(axis=1)
            radius = np.hypot(xyz[tip, :, 1] - sign * 0.51, xyz[tip, :, 2])
            uv[tip, :, 0] = 96 + (i * 107 + sign * 53) % 320 + 420 * angle[tip]
            uv[tip, :, 1] = height - 8 + 1000 * (radius - (0.327 if i % 2 else 0.347))
            mapping[name] = uv

    for uv in mapping.values():
        map_thin_edges(uv)
        uv /= (width, height)
        assert np.abs(np.linalg.det(np.diff(uv, axis=1))).min() > 1e-10
        assert (uv > 0).all() and (uv < 1).all()
    out.mkdir(exist_ok=True, parents=True)
    for suffix, channels in (("", slice(3)), ("_n", slice(3, 6)), ("_metal", slice(6, 10))):
        data = np.clip(atlas[:, :, channels].round(), 0, 255).astype(np.uint8)
        Image.fromarray(data).save(out / f"varun_hardware{suffix}.png")
    return mapping
