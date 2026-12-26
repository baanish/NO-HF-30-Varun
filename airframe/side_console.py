"""Side consoles and moving controls. Dimensions in mm."""

from itertools import pairwise

import numpy as np

X, Y, Z = np.eye(3)
TOP = X, Y, Z
SIDE = Y, Z, X
BACK = X, Z, -Y

PANELS = {"fuel": 562, "start": 4, "electric": -198, "gate": 207}
STARBOARD = {"nav": 562, "lights": 4, "air": -198, "trim_panel": 207}
KEYS = ("CLR", "0", "ENT", "7", "8", "9", "4", "5", "6", "1", "2", "3")
GATE_LENGTH = 350
FORWARD_LENGTH = 152
PANEL_LENGTHS = {"fuel": FORWARD_LENGTH, "nav": FORWARD_LENGTH, "gate": GATE_LENGTH, "trim_panel": GATE_LENGTH}
STEMS = (-420, -360)


def block(part, finish, centre, w, h, depth, axes=TOP, *, cut=2, sides=0, art=None):
    part.plate(finish, np.array(centre) / 1000, axes, w / 1000, h / 1000, depth / 1000, cut / 1000, sides, art)


def sweep(part, rings, finish, wrap=None):
    rings = np.array(rings) / 1000
    part.faces.extend([(finish, rings[0, ::-1]), (finish, rings[-1])])
    around = np.roll(rings, -1, axis=1) - np.roll(rings, 1, axis=1)
    normals = np.cross(around, np.gradient(rings, axis=0))
    normals /= np.linalg.norm(normals, axis=2, keepdims=True)
    if wrap:
        arc = np.linalg.norm(rings - np.roll(rings, 1, axis=1), axis=2).mean(axis=0)
        v = np.r_[0, np.cumsum(arc) / arc.sum()]
        widths = np.linalg.norm(np.diff(rings, axis=0), axis=2).mean(axis=1)
        u = np.r_[0, np.cumsum(widths) / widths.sum()]
    for j, (base, top) in enumerate(pairwise(rings)):
        for i in range(len(base)):
            idx = len(part.faces)
            part.normals[idx] = normals[[j, j, j + 1, j + 1], [i - 1, i, i, i - 1]]
            if wrap:
                part.panels[idx] = (
                    wrap,
                    np.column_stack((u[[j, j, j + 1, j + 1]], v[[i, i + 1, i + 1, i]])),
                )
            part.faces.append((finish, np.array([base[i - 1], base[i], top[i], top[i - 1]])))


def turn(part, finish, centre, profile, axes=TOP, sides=12):
    u, v, n = axes
    radial = np.arange(sides)[:, None] * (2 * np.pi / sides)
    circle = u * np.cos(radial) + v * np.sin(radial)
    sweep(part, [centre + n * z + circle * r for z, r in profile], finish)


def pipe(part, finish, path, r):
    path = np.array(path)
    tangents = np.gradient(path, axis=0)
    tangents /= np.linalg.norm(tangents, axis=1, keepdims=True)
    a = np.arange(8)[:, None] * (np.pi / 4)
    rings = []
    u = X
    for p, n in zip(path, tangents):
        v = np.cross(n, u)
        v /= np.linalg.norm(v)
        u = np.cross(v, n)
        rings.append(p + r * (u * np.cos(a) + v * np.sin(a)))
    sweep(part, rings, finish)


def toggle(part, x, y, up=True):
    block(part, "nickel", (x, y, 213), 18, 18, 5, sides=6)
    turn(part, "boot", (x, y, 215), [(-1, 7), (3, 6), (5, 3)], sides=8)
    angle = 0.39 if up else -0.39
    arm = Y * np.sin(angle) + Z * np.cos(angle)
    turn(part, "chrome", (x, y, 218), [(0, 2), (10, 2.3), (17, 3.6), (19, 3.1)], (X, np.cross(arm, X), arm), 8)


def selector(part, x, y):
    turn(part, "boot", (x, y, 210), [(0, 19), (4, 19), (6, 16)])
    turn(part, "enamel", (x, y, 214), [(0, 16), (11, 15), (14, 12)], sides=16)
    block(part, "bakelite", (x, y, 229), 12, 29, 12, cut=4)
    block(part, "ivory", (x, y + 8, 235), 3, 11, 1)


def guarded(part, x, y):
    block(part, "boot", (x, y, 214), 25, 39, 8)
    block(part, "red", (x, y - 2, 222), 22, 34, 14, cut=4)
    for side in (-9, 9):
        block(part, "red", (x + side, y, 227), 4, 32, 8)
    block(part, "nickel", (x, y + 15, 225), 9, 9, 27, SIDE, sides=8)


def console_case(body, side):
    block(body, "frame", (side * 440, 143.5, -77), 327, 1261, 447, cut=64)

    def rim(end, cut, z):
        yz = [(-446, 52), (-394, 0), (end - cut, 0), (end, cut)]
        return np.array([(side * 437 + s * (166 - inset), y, z) for s in (1, -1) for y, inset in yz[::s]]) / 1000

    lower = rim(774, 52, 146.5)
    upper = rim(721, 10, 196.5)
    body.faces.extend([("frame", lower[::-1]), ("frame", upper)])
    for i in range(len(lower)):
        face = np.array([lower[i - 1], lower[i], upper[i], upper[i - 1]])
        body.faces.append(("enamel" if i == 4 else "frame", face))
    block(body, "boot", (side * 404, 718, 199), 234, 6, 5)


def side_structure(body, side):
    inward = (-side * Y, Z, -side * X)
    block(body, "frame", (side * 276, 182, -55), 1054, 451, 9, inward, cut=23, art="cheek")
    block(body, "frame", (side * 585, 206, 231), 54, 1270, 108, cut=22)
    block(body, "frame", (side * 568, 209, 290), 89, 1220, 24, cut=30)
    block(body, "frame", (side * 542, 220, 252), 1090, 103, 32, inward, art="brace")
    block(body, "frame", (side * 564, 220, 303), 78, 1090, 4, (-side * X, -side * Y, Z), art="sill")
    block(body, "trim", (side * 529, 220, 305), 4, 1088, 3)
    pipe(body, "boot", [(side * 585, -323, 303), (side * 585, 763, 303)], 7)
    pipe(
        body,
        "boot",
        [
            (side * 526, -280, 218),
            (side * 526, 171, 218),
            (side * 526, 218, 225),
            (side * 526, 570, 225),
            (side * 526, 605, 242),
            (side * 526, 691, 242),
        ],
        6,
    )
    for y in (260, 487):
        block(body, "nickel", (side * 522, y, 225), 15, 8, 15, cut=3)
    for y in (72, 556):
        block(body, "boot", (side * 557, y, 307), 42, 93, 5, cut=8)
        block(body, "enamel", (side * 557, y, 314), 36, 79, 13, cut=8)
        for dy in (-27, 27):
            block(body, "nickel", (side * 557, y + dy, 323), 28, 15, 10, cut=4)
        block(body, "chrome", (side * 557, y, 326), 10, 10, 65, (Z, X, Y), sides=10)
    block(body, "boot", (side * 267, 642, 91), 132, 103, 12, inward, cut=17, art="vent")
    for z in range(62, 124, 12):
        block(body, "enamel", (side * 260, 642, z), 101, 5, 12, SIDE)


def console_panels(body, side):
    for name, y in (PANELS if side < 0 else STARBOARD).items():
        length = PANEL_LENGTHS.get(name, 196)
        block(body, "boot", (side * 404, y + length / 2, 200), 244, length + 2, 9, cut=10)
        block(body, "enamel", (side * 404, y + length / 2, 207), 240, length, 8, art=name, cut=9)


def left_console(body):
    for x in STEMS:
        block(body, "boot", (x, 406, 212), 38, 148, 5, cut=7)
        for dx in (-17, 17):
            block(body, "nickel", (x + dx, 406, 215), 3, 145, 6)
        for y in (338, 474):
            block(body, "bakelite", (x, y, 217), 32, 10, 7)
    for y in (364, 445):
        block(body, "nickel", (-329, y, 217), 8, 14, 12)
    selector(body, -484, 637)
    for x in (-412, -363, -314):
        toggle(body, x, 674, x != -363)
    for x in (-401, -328):
        block(body, "boot", (x, 609, 214), 32, 31, 8)
        block(body, "enamel", (x, 609, 220), 27, 27, 10, cut=4)
        block(body, "ivory", (x, 617, 225), 16, 3, 1)
    for x in (-478, -331):
        guarded(body, x, 138)
        toggle(body, x, 58, False)
        toggle(body, x, -64)
        toggle(body, x, -147)
    selector(body, -404, 110)
    guarded(body, -404, -95)
    turn(body, "bakelite", (-485, 268, 210), [(0, 16), (13, 16), (16, 13)])
    for a in np.arange(12) * (np.pi / 6):
        block(body, "enamel", (-485 + 16 * np.cos(a), 268 + 16 * np.sin(a), 217), 3, 3, 11, sides=6)
    block(body, "ivory", (-485, 278, 226), 3, 9, 1)
    toggle(body, -322, 267, False)


def right_console(body):
    for i, label in enumerate(KEYS):
        x, y = 314 + (i % 3) * 32, 593 + (i // 3) * 25.5
        block(body, "boot", (x, y, 213), 29, 23, 6)
        block(body, "bakelite", (x, y, 219), 26, 21, 9, art="ins_" + label, cut=4)
    selector(body, 461, 642)
    block(body, "boot", (396, 433, 214), 148, 148, 8, sides=24)
    block(body, "enamel", (396, 433, 219), 132, 132, 8, sides=24)
    block(body, "nickel", (396, 433, 223), 121, 121, 2, sides=24)
    for x in (336, 398):
        toggle(body, x, 283, x == 398)
    guarded(body, 472, 279)
    for x in (338, 464):
        selector(body, x, 115)
    for x in (335, 404, 473):
        toggle(body, x, 42)
    selector(body, 339, -84)
    for i in range(3):
        for j in range(3):
            centre = 417 + 33 * j, -147 + 48 * i, 210
            block(body, "nickel", (*centre[:2], 213), 19, 19, 6, sides=6)
            turn(body, "boot", centre, [(4, 8), (14, 8), (16, 6)], sides=8)
            block(body, "ivory", (*centre[:2], 226), 6, 6, 1, sides=8)


def stick_head(part):
    for z, r in [(255, 33), (366, 27)]:
        turn(part, "boot", (396 if z < 300 else 388, 433 if z < 300 else 414, z), [(-2, r), (1, r + 1), (3, r)])
    block(part, "bakelite", (379, 403, 372), 65, 55, 15, cut=14)
    block(part, "boot", (379, 403, 378), 60, 54, 7, cut=12)
    axes = X, 0.28 * Y + 0.96 * Z, 0.28 * Z - 0.96 * Y
    centre = np.array((371, 378, 402))
    block(part, "boot", centre, 74, 53, 21, axes, cut=14)
    block(part, "enamel", centre + axes[2] * 10, 70, 49, 8, axes, cut=13, art="faceplate")
    for dx, dy, r, color in [
        (-14, 5, 12, "bakelite"),
        (13, 10, 8, "red"),
        (14, -10, 7, "bakelite"),
        (-9, -14, 5, "ivory"),
    ]:
        pos = centre + X * dx + axes[1] * dy + axes[2] * 14
        turn(part, "nickel", pos, [(-1, r), (2, r), (3, r - 1)], axes)
        turn(part, "boot", pos, [(2, r - 1), (6, r - 2)], axes)
        turn(part, color, pos, [(5, r * 0.65), (8, r * 0.83), (10, r * 0.68)], axes)
        if color == "bakelite":
            for j in (-1, 0, 1):
                block(part, "boot", pos + axes[2] * 10 + X * j * r * 0.34, r * 0.16, r * 0.9, 2, axes)
    block(part, "bakelite", (370, 401, 423), 40, 32, 9, cut=10)
    turn(part, "boot", (370, 401, 426), [(0, 14), (3, 14), (5, 9), (9, 8)])
    turn(part, "enamel", (370, 401, 434), [(0, 8), (4, 13), (7, 12), (8, 9)], sides=8)
    block(part, "ivory", (370, 401, 442), 15, 3, 1)
    block(part, "ivory", (370, 401, 442), 3, 15, 1.3)
    block(part, "boot", (388, 441, 380), 28, 34, 13, BACK, cut=7)
    block(part, "red", (388, 446, 371), 21, 35, 12, BACK, cut=5)
    block(part, "red", (388, 441, 356), 20, 17, 9, cut=4)
    turn(part, "nickel", (372, 394, 367), [(0, 10), (9, 10), (11, 8)], (-Y, Z, -X))
    block(part, "bakelite", (357, 394, 367), 20, 12, 12, (-Y, Z, -X))


def twin_throttle(part):
    contour = np.array(
        [
            (-38, -16),
            (-36, -26),
            (-29, -32),
            (19, -32),
            (33, -27),
            (43, -15),
            (46, -4),
            (45, 10),
            (39, 22),
            (30, 30),
            (17, 35),
            (0, 36),
            (-15, 33),
            (-27, 25),
            (-34, 15),
            (-38, 3),
        ]
    )
    for x in STEMS:
        block(part, "nickel", (x, 374, 199), 18, 26, 157, cut=4)
        block(part, "boot", (x, 374, 262), 30, 37, 19, cut=7)
        block(part, "enamel", (x, 377, 271), 44, 51, 13, cut=8)
        rings = []
        for dx, s in [
            (-28, 0.82),
            (-27, 0.93),
            (-24, 0.98),
            (-20, 1),
            (0, 1.01),
            (20, 1),
            (24, 0.98),
            (27, 0.93),
            (28, 0.82),
        ]:
            rings.append(np.column_stack([np.full(len(contour), x + dx), contour * s + (378, 303)]))
        sweep(part, rings, "bakelite", "palm")
        block(part, "enamel", (x, 341, 294), 44, 26, 8, BACK, cut=6, art="lever_l" if x == -420 else "lever_r")
        block(part, "boot", (x, 420, 292), 29, 32, 10, BACK, cut=6)
        block(part, "nickel", (x, 426, 292), 21, 23, 7, BACK, cut=5)
        block(part, "ivory", (x, 373, 242), 20, 5, 3)
    block(part, "nickel", (-390, 351, 285), 22, 12, 8)
    block(part, "boot", (-331, 382, 302), 72, 55, 4, SIDE, cut=16)
    block(part, "bakelite", (-324, 382, 302), 69, 52, 13, SIDE, cut=15, art="thumb")
    for y, z, r in [(397, 309, 13), (366, 293, 8)]:
        turn(part, "nickel", (-318, y, z), [(0, r), (3, r), (5, r - 2)], SIDE)
        turn(part, "boot", (-314, y, z), [(0, r - 2), (4, r - 3)], SIDE)
    turn(part, "red", (-311, 366, 293), [(0, 5), (4, 5), (5, 4)], SIDE)
    turn(part, "enamel", (-311, 397, 309), [(0, 7), (4, 11), (7, 10), (8, 7)], SIDE)
    for z in (305, 309, 313):
        block(part, "boot", (-303, 397, z), 11, 2, 2, SIDE)
    block(part, "enamel", (-315, 365, 315), 21, 12, 9, SIDE)
    block(part, "ivory", (-309, 366, 315), 6, 11, 7, SIDE)
