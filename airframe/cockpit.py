"""Varun cockpit. Metres right, forward from the eye, up from the airframe datum."""

from itertools import pairwise
from math import cos, sin, tau

import numpy as np
from side_console import (
    FORWARD_LENGTH,
    block,
    console_case,
    console_panels,
    left_console,
    pipe,
    right_console,
    side_structure,
    stick_head,
    sweep,
    twin_throttle,
)

SETBACK = 0.110
PIVOTS = {"joystick": (0.396, 0.433 - SETBACK, 0.218), "throttle": (-0.39, 0.374 - SETBACK, 0.114)}


class Part:
    def __init__(self):
        self.faces = []
        self.normals = {}
        self.panels = {}

    def set_back(self, first=0):
        self.faces[first:] = [(finish, face - SETBACK * Y) for finish, face in self.faces[first:]]

    def grip(self, material, rows, folds=False):
        t = np.arange(24) * tau / 24
        rings = np.array(
            [np.column_stack((x + a * np.cos(t), y + b * np.sin(t), np.full_like(t, z))) for x, y, z, a, b in rows]
        )
        self.faces.extend([(material, rings[0][::-1]), (material, rings[-1])])
        around = np.roll(rings, -1, axis=1) - np.roll(rings, 1, axis=1)
        normals = np.cross(around, np.gradient(rings, axis=0))
        for j, (base, top) in enumerate(pairwise(rings)):
            band = np.cross(around[j : j + 2], top - base) if folds else normals[j : j + 2]
            band = band / np.linalg.norm(band, axis=2, keepdims=True)
            for i in range(len(base)):
                self.normals[len(self.faces)] = band[[0, 0, 1, 1], [i - 1, i, i, i - 1]]
                self.faces.append((material, np.array([base[i - 1], base[i], top[i], top[i - 1]])))

    def plate(self, material, centre, axes, width, height, depth, cut=0.004, sides=0, art=None):
        a, b = width / 2, height / 2
        c = min(cut, a * 0.8, b * 0.8)
        if sides:
            loop = [(a * cos(i * tau / sides), b * sin(i * tau / sides)) for i in range(sides)]
        else:
            loop = [
                (-a + c, -b),
                (a - c, -b),
                (a, -b + c),
                (a, b - c),
                (a - c, b),
                (-a + c, b),
                (-a, b - c),
                (-a, -b + c),
            ]
        u, v, n = axes
        face = np.array([centre + x * u + y * v for x, y in loop])
        front, back = face + n * depth / 2, face - n * depth / 2
        if art:
            self.panels[len(self.faces)] = (art, np.array(loop) / (width, height) + 0.5)
        self.faces.extend([(material, front), (material, back[::-1])])
        for i in range(len(loop)):
            self.faces.append((material, np.array([back[i - 1], back[i], front[i], front[i - 1]])))


X, Y, Z = np.eye(3)
TOP = X, Y, Z
FRONT = X, Z, -Y


def deck(body, glass=None, lamps=None, terrain=None):
    origin = np.array([0.0, 0.892, 0.437])
    up = 0.342 * Y + 0.939693 * Z
    normal = np.cross(X, up)
    axes = X, up, normal

    def point(x, y, z):
        return origin + x * X + y * up + z * normal

    def panel(mat, x, y, z, w, h, d, cut=0.005, sides=0, art=None):
        body.plate(mat, point(x, y, z), axes, w, h, d, cut, sides, art)

    def knob(x, y, z, d):
        panel("boot", x, y, z, d + 0.009, d + 0.009, 0.01, sides=16)
        panel("nickel", x, y, z + 0.005, d + 0.002, d + 0.002, 0.004, sides=16)
        panel("bakelite", x, y, z + 0.013, d, d, 0.016, sides=16)
        panel("enamel", x, y, z + 0.021, d * 0.83, d * 0.83, 0.004, sides=12, art="encoder")
        panel("ivory", x, y + d * 0.24, z + 0.023, 0.0026, d * 0.41, 0.0015)
        for angle in np.arange(10) * tau / 10:
            panel(
                "enamel",
                x + d * 0.485 * cos(angle),
                y + d * 0.485 * sin(angle),
                z + 0.014,
                0.003,
                0.003,
                0.012,
                sides=5,
            )

    def display(x, y, w, h, uv):
        panel("enamel", x, y, 0.002, w + 0.032, h + 0.032, 0.033, 0.013)
        panel("boot", x, y, 0.018, w + 0.012, h + 0.012, 0.006)
        if glass is None:
            return
        for side in (-1, 1):
            panel("bakelite", x + side * (w / 2 + 0.010), y, 0.020, 0.011, h + 0.009, 0.009, 0.002)
            panel("frame", x, y + side * (h / 2 + 0.009), 0.020, w + 0.012, 0.009, 0.007, 0.002)
            for end in (-1, 1):
                bx = x + side * (w / 2 + 0.009)
                by = y + end * (h / 2 - 0.006)
                panel("nickel", bx, by, 0.0245, 0.005, 0.005, 0.001, sides=8)
                panel("boot", bx, by, 0.025, 0.004, 0.001, 0.0006)
        glass.faces.append(
            (
                uv,
                np.array(
                    [point(x + i * w / 2, y + j * h / 2, 0.0215) for i, j in [(-1, -1), (1, -1), (1, 1), (-1, 1)]]
                ),
            )
        )

    panel("frame", 0, -0.122, -0.115, 0.97, 0.509, 0.17, 0.103)
    panel("frame", 0, -0.102, -0.054, 0.894, 0.477, 0.09, 0.075, art="fascia")
    panel("enamel", 0, -0.018, -0.02, 0.807, 0.331, 0.039, 0.049, art="surround")
    panel("boot", 0, 0.141, -0.01, 0.71, 0.028, 0.115, 0.013, art="brow")
    display(0, 0, 0.624, 0.624 * 363 / 1024, (0, 149, 1024, 512))
    display(-0.112, -0.212, 0.156, 0.156 * 149 / 228, (790, 0, 1018, 149))
    display(0.095, -0.212, 0.145, 0.145 * 149 / 212, (416, 0, 628, 149))
    if glass is None:
        return
    for x, title in [(-0.112, "WPN / CM"), (0.095, "FLIGHT")]:
        panel("enamel", x, -0.286, 0.002, 0.098, 0.023, 0.033, art="legend:" + title)
    for sign in [-1, 1]:
        x = sign * 0.36
        panel("boot", x, -0.002, 0.003, 0.055, 0.228, 0.022, 0.011)
        panel("frame", x, -0.002, 0.013, 0.051, 0.222, 0.006, 0.009, art="strip")
        keys = ("RDR", "RNG", "TGT", "MAP", "NAV") if sign < 0 else ("SMS", "ENG", "SYS", "BIT", "SET")
        for i, key in enumerate(keys):
            y = 0.026 - i * 0.021
            panel("bakelite", x, y, 0.020, 0.037, 0.017, 0.011, 0.002, art="legend:" + key)
        for bulb, y, label in [(lamps, 0.084, "MSL"), (terrain, 0.057, "TERR")]:
            panel("boot", x, y, 0.016, 0.044, 0.024, 0.009, art="legend:" + label)
            panel("boot", x, y - 0.006, 0.021, 0.037, 0.006, 0.002)
            bulb.plate("light", point(x, y - 0.006, 0.0225), axes, 0.036, 0.006, 0.002)
        knob(x, -0.089, 0.017, 0.031)
        panel("boot", 0, sign * 0.123, 0.009, 0.622, 0.019, 0.019)
        for i in range(6):
            bx = sign * (0.072 + 0.044 * i)
            panel("enamel", bx, -0.124, 0.024, 0.035, 0.015, 0.012, 0.002, art="softkey")
        panel("trim", sign * 0.345, -0.136, 0.001, 0.069, 0.003, 0.005)
        panel("boot", sign * 0.294, -0.218, -0.005, 0.155, 0.133, 0.024, 0.013, art="stores" if sign < 0 else "radio")
        keys = (
            ("ARM", "SAFE", "SEL", "A/A", "A/G", "NAV", "CM", "IR", "RF")
            if sign < 0
            else ("UHF", "VHF", "IFF", "CH", "VOL", "SQL", "DL", "ID", "EMC")
        )
        for i, key in enumerate(keys):
            bx, by = sign * 0.302 + 0.035 * (i % 3 - 1), -0.18 - (i // 3) * 0.033
            panel("enamel", bx, by, 0.01, 0.031, 0.026, 0.008, 0.003)
            panel("bakelite", bx, by, 0.015, 0.029, 0.024, 0.009, 0.002, art="legend:" + key)
        knob(sign * 0.235, -0.21, 0.009, 0.024)
    panel("enamel", 0, -0.124, 0.024, 0.088, 0.017, 0.012, art="legend:HF-30")
    panel("boot", -0.393, -0.205, -0.001, 0.044, 0.094, 0.019, art="jettison")
    panel("red", -0.393, -0.196, 0.018, 0.026, 0.044, 0.031, 0.007)
    panel("nickel", -0.393, -0.174, 0.029, 0.034, 0.008, 0.008, 0.002)
    for dx in [-0.011, 0.011]:
        panel("red", -0.393 + dx, -0.197, 0.034, 0.004, 0.042, 0.006)
    panel("frame", -0.006, -0.218, -0.003, 0.036, 0.09, 0.02, art="brightness")
    knob(-0.006, -0.218, 0.009, 0.025)


def consoles(body, simple=False):
    for sign in [-1, 1]:
        console_case(body, sign)
        if not simple:
            side_structure(body, sign)
            first = len(body.faces)
            console_panels(body, sign)
            if sign < 0:
                left_console(body)
            else:
                right_console(body)
            body.set_back(first)
            pedals(body, sign)
            continue
        body.plate("frame", (sign * 0.585, 0.206, 0.231), TOP, 0.054, 1.27, 0.108, 0.022)
        body.plate("enamel", (sign * 0.568, 0.209, 0.29), TOP, 0.089, 1.22, 0.024, 0.03)
        body.plate("trim", (sign * 0.53, 0.209, 0.302), TOP, 0.004, 1.11, 0.003)
        first = len(body.faces)
        body.plate(
            "frame",
            (sign * 0.402, 0.381, 0.199),
            TOP,
            0.226,
            0.343,
            0.025,
            0.026,
            art="gate" if sign < 0 else "trim_panel",
        )
        block(
            body,
            "enamel",
            (sign * 404, 562 + FORWARD_LENGTH / 2, 204),
            240,
            FORWARD_LENGTH,
            21,
            art="fuel" if sign < 0 else "nav",
        )
        for y, name in zip((0.098, -0.11), ("start", "electric") if sign < 0 else ("lights", "air")):
            body.plate("enamel", (sign * 0.404, y, 0.204), TOP, 0.240, 0.201, 0.021, art=name)
        if sign > 0:
            body.plate("boot", (0.396, 0.433, 0.232), TOP, 0.123, 0.123, 0.055, sides=8)
            body.plate("frame", (0.39, 0.421, 0.314), TOP, 0.041, 0.05, 0.147)
            body.plate("enamel", (0.376, 0.402, 0.389), TOP, 0.069, 0.075, 0.06, 0.019)
            body.plate("bakelite", (0.37, 0.402, 0.424), TOP, 0.022, 0.022, 0.012, sides=8)
        else:
            for dx in [-0.42, -0.36]:
                body.plate("bakelite", (dx, 0.374, 0.244), TOP, 0.021, 0.030, 0.081)
                body.plate("boot", (dx, 0.38, 0.3), TOP, 0.058, 0.078, 0.065, 0.014)
                body.plate("frame", (dx, 0.38, 0.332), TOP, 0.047, 0.045, 0.005, 0.009)
                body.plate("boot", (dx, 0.41, 0.214), TOP, 0.044, 0.228, 0.007)
        body.set_back(first)
    body.plate("frame", (0, 0.891, -0.273), TOP, 0.555, 0.605, 0.033, 0.024)
    body.plate("boot", (0, 1.155, -0.087), FRONT, 0.863, 0.437, 0.044, 0.086)
    if not simple:
        block(body, "enamel", (0, 737, -253), 66, 265, 11, cut=8, art="adjust")
        block(body, "boot", (0, 763, -245), 22, 157, 8)
        block(body, "nickel", (0, 752, -238), 14, 24, 14)
        block(body, "bakelite", (0, 752, -230), 48, 23, 13, cut=5)
        for y in (746, 752, 758):
            block(body, "frame", (0, y, -223), 37, 3, 3)


def pedals(body, sign):
    x = sign * 129
    block(body, "boot", (x, 715, -256), 157, 204, 12, art="tread", cut=11)
    block(body, "frame", (x, 982, -101), 44, 79, 315, FRONT, cut=12)
    block(body, "enamel", (x, 851, -99), 44, 44, 165, (Y, Z, X), sides=12)
    for dx in (-81, 81):
        block(body, "nickel", (x + dx, 851, -99), 21, 21, 7, (Y, Z, X), sides=6)
    up = 0.245 * Y + 0.9695 * Z
    normal = np.cross(X, up)
    axes = X, up, normal

    def pedal(dx, dy, dz):
        return np.array([x, 827, -137]) + dx * X + dy * up + dz * normal

    block(body, "enamel", pedal(0, 0, 0), 137, 207, 22, axes, cut=20, art="pedal")
    block(body, "boot", pedal(0, 50, 13), 116, 81, 9, axes, cut=10)
    for dy in range(20, 90, 15):
        block(body, "bakelite", pedal(0, dy, 18), 103, 7, 6, axes)
    for dx in (-65, 65):
        block(body, "frame", pedal(dx, -34, 9), 8, 94, 25, axes, cut=4)
    block(body, "enamel", pedal(0, -90, 22), 130, 14, 52, axes, cut=6)
    block(body, "nickel", pedal(0, -83, 22), 108, 3, 36, axes)
    pipe(
        body,
        "boot",
        [
            (sign * 216, 845, -103),
            (sign * 238, 847, -116),
            (sign * 249, 827, -157),
            (sign * 249, 796, -201),
            (sign * 249, 752, -222),
            (sign * 249, 664, -222),
            (sign * 249, 634, -257),
        ],
        8,
    )
    for y in (693, 731):
        block(body, "enamel", (sign * 249, y, -234), 22, 11, 48, cut=4)


def windscreen(body):
    rail = [
        (-221, 663, 454),
        (0, 685, 403),
        (170, 699, 370),
        (300, 707, 350),
        (480, 714, 327),
        (650, 715, 312),
        (800, 711, 304),
        (950, 699, 301),
        (1080, 684, 301),
        (1200, 665, 300),
    ]
    for side in (-1, 1):
        section = [(-24, -8), (-19, -5), (16, -5), (19, -9), (19, -20), (13, -26), (-24, -26)]
        rings = [[(side * (x - 35 + dx), y, z + dz) for dx, dz in section[::side]] for y, x, z in rail]
        sweep(body, rings, "frame")
        pipe(body, "boot", [(side * (x - 25), y, z - 7) for y, x, z in rail], 6)
        for y, x, z in rail[1:-1]:
            block(body, "bakelite", (side * (x - 47), y, z - 4), 12, 12, 4, sides=8)
            block(body, "enamel", (side * (x - 47), y, z - 2), 8, 2, 1)
        for y in (190, 390, 702):
            block(body, "frame", (side * 632, y, 277), 80, 29, 37, cut=7)
        for y, height in ((190, 63), (390, 36)):
            block(body, "frame", (side * 656, y, 290 + height / 2), 24, 25, height, cut=5)
        for y in (197, 378):
            block(body, "frame", (side * 610, y, 310), 34, 33, 74, cut=6)
            block(body, "nickel", (side * 610, y, 346), 24, 24, 7, sides=6)
        pipe(
            body,
            "bakelite",
            [
                (side * 610, 197, 340),
                (side * 610, 197, 361),
                (side * 610, 212, 378),
                (side * 610, 232, 382),
                (side * 610, 343, 382),
                (side * 610, 362, 378),
                (side * 610, 378, 361),
                (side * 610, 378, 340),
            ],
            10,
        )
        for y in (234, 341):
            block(body, "enamel", (side * 610, y, 382), 23, 23, 9, (Z, X, Y), sides=12)
        block(body, "frame", (side * 627, 1221, 320), 40, 32, 107, (X, 0.8 * Y - 0.6 * Z, 0.6 * Y + 0.8 * Z), cut=5)


def controls(stick, throttle):
    stick.grip(
        "boot",
        [
            (0.396, 0.433, z, r, r)
            for z, r in [
                (0.211, 0.045),
                (0.222, 0.059),
                (0.228, 0.046),
                (0.232, 0.052),
                (0.238, 0.035),
                (0.243, 0.04),
                (0.25, 0.022),
            ]
        ],
        folds=True,
    )
    stick.grip(
        "bakelite",
        [
            (0.396, 0.433, 0.245, 0.023, 0.023),
            (0.396, 0.433, 0.254, 0.032, 0.033),
            (0.396, 0.433, 0.261, 0.032, 0.033),
            (0.395, 0.43, 0.268, 0.021, 0.023),
            (0.393, 0.426, 0.322, 0.018, 0.022),
            (0.388, 0.414, 0.365, 0.019, 0.021),
            (0.383, 0.411, 0.374, 0.028, 0.027),
            (0.373, 0.405, 0.39, 0.035, 0.03),
            (0.37, 0.402, 0.412, 0.032, 0.029),
            (0.37, 0.402, 0.422, 0.023, 0.021),
        ],
    )
    stick_head(stick)
    twin_throttle(throttle)
    stick.set_back()
    throttle.set_back()


def cockpit():
    parts = {
        key: Part()
        for key in ("cockpit_interior", "targetScreen", "warningLights", "warningLightsTerrain", "joystick", "throttle")
    }
    body = parts["cockpit_interior"]
    deck(body, parts["targetScreen"], parts["warningLights"], parts["warningLightsTerrain"])
    proxy = parts["cockpit_interior_simple"] = Part()
    deck(proxy)
    consoles(proxy, simple=True)
    consoles(body)
    windscreen(body)
    controls(parts["joystick"], parts["throttle"])
    return parts
