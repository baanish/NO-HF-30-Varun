"""Paint, relief and surface response of the port console."""

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from side_console import GATE_LENGTH, KEYS, PANELS, STARBOARD, STEMS

FINISH = {
    "boot": ("#191d20", 0, 49),
    "bakelite": ("#313638", 4, 144),
    "enamel": ("#303337", 21, 78),
    "frame": ("#282c2f", 14, 62),
    "trim": ("#679497", 32, 102),
    "chrome": ("#dae0dc", 222, 165),
    "nickel": ("#979c9b", 166, 110),
    "ivory": ("#d1d4c8", 8, 95),
    "red": ("#ad3021", 14, 111),
}
WHITE = "#e0e3d9"
GOLD = "#e8b960"
BLACK = "#0e1214"


class Tile:
    def __init__(self, size, p, finish):
        self.size = size
        self.p = p
        color, metal, gloss = FINISH[finish]
        res = tuple(round(x * p) for x in size)
        self.layers = [
            Image.new("RGB", res, color),
            Image.new("L", res, 128),
            Image.new("L", res, 255),
            Image.new("RGBA", res, (metal, metal, metal, gloss)),
        ]
        self.ink = ImageDraw.Draw(self.layers[0])

    def at(self, x, y):
        return round(x * self.p), round((self.size[1] - y) * self.p)

    def box(self, x, y, w, h, color, z=128, r=1, metal=None, ao=255):
        bounds = (*self.at(x - w / 2, y + h / 2), *self.at(x + w / 2, y - h / 2))
        for layer, value in zip(self.layers, [color, z, ao, metal]):
            if value is not None:
                ImageDraw.Draw(layer).rounded_rectangle(bounds, round(self.p * r), fill=value)

    def line(self, x, y, u, v, width=1, color=WHITE):
        self.ink.line((self.at(x, y), self.at(u, v)), fill=color, width=max(1, round(self.p * width)))

    def text(self, x, y, text, sz=10, color=WHITE):
        font = ImageFont.load_default(size=round(sz * self.p))
        self.ink.text(self.at(x, y), text, font=font, fill=color, anchor="mm", stroke_width=int(self.p * sz >= 26))

    def screw(self, x, y, r=4):
        self.box(x, y, r * 2.8, r * 2.8, "#161e23", 70, r * 1.4, ao=140)
        self.box(x, y, r * 2, r * 2, "#737879", 170, r, (140, 140, 140, 102))
        self.box(x, y, r * 1.6, 1.5, BLACK, 93)
        self.box(x, y, 1.5, r * 1.6, BLACK, 93)

    def dial(self, x, y, caption, options, marks=None):
        self.box(x, y, 44, 44, BLACK, 101, 22, ao=98)
        for i, (deg, label) in enumerate(zip(np.linspace(-1.05, 1.05, len(options)), options)):
            a, b = math.sin(deg), math.cos(deg)
            self.line(x + a * 21, y + b * 21, x + a * 26, y + b * 26, 1.7)
            tx, ty = marks[i] if marks else (x + a * 33, y + b * 33)
            self.text(tx, ty, label, 8)
        self.text(x, y - 34, caption, 10)

    def switch(self, x, y, title, low):
        self.box(x, y, 23, 23, BLACK, 92, 12, ao=95)
        self.text(x, y + 21, title, 11)
        self.text(x, y - 21, low, 9)

    def guard(self, x, y, title):
        self.box(x, y, 39, 51, BLACK, 90, 4, ao=160)
        for dx in (-17, 17):
            for dy in range(-22, 23, 7):
                self.line(x + dx - 2, y + dy - 2, x + dx + 2, y + dy + 2, 2.8, GOLD)
        self.text(x, y - 36, title, 11)

    def plaque(self, x, y, title, note):
        self.box(x, y, 100, 37, "#abb4b3", 157, 2, (98, 98, 98, 94))
        self.text(x, y + 8, title, 9, BLACK)
        self.line(x - 45, y + 1, x + 45, y + 1, 1, BLACK)
        self.text(x, y - 7, note, 7, BLACK)
        for dx in (-46, 46):
            self.screw(x + dx, y, 1.5)

    def panel(self, name):
        h = self.size[1]
        self.box(120, h / 2, 240, h, "#747b7b", 92, 8)
        self.box(120, h / 2, 238, h - 2, BLACK, 98, 8)
        self.box(120, h / 2, 235, h - 5, "#22262a", 141, 7)
        for y in (10, h - 10):
            self.screw(10, y)
            self.screw(170 if name == "nav" and y == 10 else 230, y)
        if name == "fuel":
            self.text(123, 180, "FUEL", 13)
            self.line(15, 165, 225, 165)
            self.line(84, 165, 84, 26)
            self.dial(40, 97, "XFER", ["AFT", "AUTO", "FWD"], [(13, 83), (43, 149), (69, 119)])
            for x, s in [(112, "L PMP"), (161, "X FEED"), (210, "R PMP")]:
                self.box(x, 145, 23, 23, BLACK, 92, 12, ao=95)
                self.text(x, 120, s, 11)
            self.line(95, 100, 224, 100)
            for x, label in [(123, "PROBE"), (196, "EXT TANK")]:
                self.box(x, 61, 36, 44, BLACK, 96, 5, ao=120)
                self.text(x, 23, label, 11)
        elif name == "start":
            self.text(120, 180, "ENGINE", 14)
            for x, s in [(46, "L"), (193, "R")]:
                self.guard(x, 134, s + " CUT")
                self.switch(x, 54, s + " START", "NORM")
            self.dial(120, 106, "IGN", ["A", "BOTH", "B"])
        elif name == "electric":
            self.text(120, 180, "ELECTRICAL", 14)
            for x, s in [(46, "L"), (193, "R")]:
                self.switch(x, 134, s + " GEN", "OFF")
                self.switch(x, 51, s + " BUS", "ISOL")
            self.guard(120, 103, "BATTERY")
        elif name == "nav":
            self.text(120, 180, "NAVIGATION", 14)
            self.line(15, 165, 225, 165)
            self.line(112, 165, 112, 26)
            self.dial(177, 103, "INS", ["OFF", "ALIGN", "NAV"], [(145, 120), (167, 151), (216, 123)])
            self.box(62, 90, 100, 134, BLACK, 81, 7, ao=96)
        elif name == "lights":
            self.text(120, 180, "LIGHTS", 14)
            for x, s in [(54, "PANEL"), (180, "FLOOD")]:
                self.dial(x, 111, s, ["DIM", "MID", "BRT"])
            for x, s in [(51, "NAV"), (120, "STROBE"), (189, "FORM")]:
                self.switch(x, 38, s, "OFF")
        elif name == "air":
            self.text(55, 176, "OXYGEN", 13)
            self.dial(55, 114, "FLOW", ["OFF", "NORM", "100%"])
            self.line(105, 15, 105, 181)
            self.text(166, 176, "BREAKERS", 13)
            for i, s in enumerate(("RAD", "FCS", "COM")):
                for j in range(3):
                    x, y = 133 + 33 * j, 51 + 48 * i
                    self.box(x, y, 25, 25, BLACK, 76, 13, ao=101)
                    self.text(x, y - 19, s + str(j + 1), 8)
        elif name == "trim_panel":
            for i in range(12):
                a = i * np.pi / 6
                x, y = 112 + 85 * np.sin(a), 226 + 85 * np.cos(a)
                self.screw(x, y, 4)
            for x in (13, 218):
                for j in range(11):
                    self.box(x, 166 + j * 12, 12, 6, BLACK, 64, 3, ao=92)
            self.box(112, 226, 160, 160, BLACK, 62, 80, ao=113)
            self.text(112, 330, "FLIGHT CONTROLS", 13)
            self.line(24, 127, 216, 127)
            self.switch(52, 76, "TRIM", "RESET")
            self.switch(114, 76, "DAMP", "OFF")
            self.guard(188, 72, "FCS RST")
            self.text(82, 24, "PITCH     /     ROLL", 9)
        else:
            self.plaque(120, 314, "POWER LEVER", "HF 30    /    QD 02   -   16")
            self.text(39, 30, "FRICTION", 11)
            self.switch(202, 60, "A/T", "OFF")
            for x in STEMS:
                x += 524
                self.box(x, 199, 47, 158, BLACK, 71, 7, ao=117)
                for y in (113, 285):
                    self.screw(x, y, 3)
            for i in range(11):
                y = 167 + i * 6.4
                self.line(71, y, 61 if i % 5 else 56, y, 1.7)
            for y, s in [(167, "IDLE"), (212, "MIL"), (231, "A/B")]:
                self.text(36, y, s, 12, GOLD if s == "A/B" else WHITE)
            self.line(191, 167, 191, 231, 2)
            self.text(212, 231, "MAX", 10, GOLD)
            self.text(212, 167, "MIN", 10)
            self.line(24, 95, 216, 95)
            self.text(120, 74, "L      /      R", 13)
            self.box(120, 40, 55, 19, BLACK, 103, 3)
            self.text(120, 40, "LINK", 12)
            for x in (10, 230):
                self.screw(x, 171)

    def maps(self, rng):
        rgb, relief, occ, metal = self.layers
        h, w = rgb.height, rgb.width
        grain = rng.normal(0, 1, (h, w))
        stain = (
            np.asarray(
                Image.fromarray(rng.integers(0, 256, (h // 16, w // 16), dtype=np.uint8)).resize(
                    (w, h), Image.Resampling.BICUBIC
                ),
                float,
            )
            / 128
            - 1
        )
        z = np.asarray(relief.filter(ImageFilter.GaussianBlur(0.8)), float)
        dy, dx = np.gradient(z / 84 + grain * 0.024)
        dirt = np.asarray(occ.filter(ImageFilter.GaussianBlur(4)), float)
        edge = np.clip((z - np.asarray(relief.filter(ImageFilter.GaussianBlur(3)))) / 15, 0, 1)
        wear = edge * np.maximum(0, stain + 0.21 * grain)
        shade = grain * 2 + stain * 2.2 + wear * 43
        normals = np.dstack((-dx, dy, np.ones_like(z)))
        normals /= np.linalg.norm(normals, axis=2, keepdims=True)
        response = np.array(metal, float)
        response[:, :, :3] += wear[:, :, None] * 112
        response[:, :, 3] += np.round(stain * 6) + wear * 45

        def bitmap(a):
            return Image.fromarray(np.clip(a, 0, 255).round().astype(np.uint8))

        return [
            bitmap(np.asarray(rgb) + shade[:, :, None]),
            bitmap((normals + 1) * 127.5),
            bitmap(dirt * (0.97 + 0.03 * stain)),
            bitmap(response),
        ]


def instruments(place, tiles):
    t = Tile((807, 331), 1.32, "frame")
    t.box(403.5, 165.5, 804, 328, BLACK, 94, 23)
    t.box(403.5, 165.5, 800, 324, "#222629", 141, 21)
    for x in (13, 794):
        for y in (90, 170, 248):
            t.screw(x, y, 3.7)
    for x in (43, 764):
        t.box(x, 181, 61, 239, BLACK, 68, 10, ao=112)
    place("surround", t, 0, 0, 0)
    t = Tile((894, 477), 1.1, "frame")
    for x in (30, 864):
        for y in (105, 215, 312, 398):
            t.screw(18 if x == 30 and y == 105 else x, y, 5)
        for i in range(12):
            t.box(x, 239 + 5 * i, 18, 2, BLACK, 68, 1, ao=116)
        t.box(x, 166, 4, 59, BLACK, 76, 2)
    for x in (245, 649):
        for i in range(15):
            t.box(x + 6 * (i - 7), 32, 3, 18, BLACK, 75, 1, ao=140)
    t.box(447, 28, 100, 32, BLACK, 105, 3, ao=160)
    t.text(447, 28, "HF 30   VARUN", 11, "#afb5b1")
    for x in (166, 307, 586, 728):
        t.screw(x, 24)
    place("fascia", t, 0, 466, 0)
    for i, name in enumerate(("stores", "radio")):
        t = Tile((155, 133), 3, "boot")
        t.box(77.5, 66.5, 151, 129, "#424547", 96, 12)
        t.box(77.5, 66.5, 148, 126, "#24272a", 143, 10)
        t.text(77.5, 122, name.upper(), 10)
        for x in (14, 141):
            for y in (13, 120):
                t.screw(x, y, 3)
        x = 137 if i == 0 else 18
        for a in np.linspace(-2.2, 2.2, 9):
            u, v = math.sin(a), math.cos(a)
            t.line(x + 16 * u, 74 + 16 * v, x + 19 * u, 74 + 19 * v, 1)
        t.text(x, 47, "QTY" if i == 0 else "CH", 7)
        place(name, t, 1090 + 485 * i, 0, 0)
    t = Tile((710, 28), 1.33, "boot")
    for y in (4, 24):
        t.box(355, y, 688, 2, BLACK, 94, 1, ao=154)
    for x in (35, 178, 532, 675):
        t.screw(x, 14, 3.5)
    for x in (93, 557):
        for i in range(13):
            t.box(x + 5 * i, 14, 2, 10, BLACK, 70, 1, ao=90)
    place("brow", t, 1090, 422, 0)
    t = Tile((51, 222), 2.35, "frame")
    for y in (11, 211):
        for x in (7, 44):
            t.screw(x, y, 2.7)
    for i in range(5):
        t.box(25.5, 139 - 21 * i, 42, 20, BLACK, 93, 4, ao=110)
    place("strip", t, 2060, 0, 0)
    t = Tile((44, 94), 3.5, "boot")
    t.text(22, 12, "JET", 10)
    for x in (5, 39):
        for y in range(27, 84, 7):
            t.line(x - 2, y - 2, x + 2, y + 2, 3, GOLD)
    place("jettison", t, 2200, 0, 0)
    t = Tile((36, 90), 3.5, "frame")
    t.text(18, 18, "BRT", 9)
    for x in (7, 29):
        t.screw(x, 80, 3)
    place("brightness", t, 2372, 0, 0)
    t = Tile((30, 30), 4, "bakelite")
    t.box(15, 15, 27, 27, "#202427", 150, 14)
    place("encoder", t, 2520, 0, 0)
    t = Tile((35, 15), 4, "enamel")
    t.line(13, 7, 22, 7, 2)
    place("softkey", t, 2518, 150, 0)
    for i, name in enumerate(sorted(n for n in tiles if n.startswith("legend:"))):
        label = name.split(":")[1]
        alert = label in ("MSL", "TERR")
        w = 72 if len(label) > 4 else 36
        t = Tile((w, 22), 126 / w, "enamel")
        t.box(w / 2, 11, w - 1, 21, "#484a4c", 116, 3)
        t.box(w / 2, 11, w - 2, 20, "#24282a", 144, 3)
        t.text(w / 2, 15 if alert else 11, label, 12 if w == 72 else 9 if alert or len(label) > 3 else 10)
        place(name, t, 1090 + (i % 10) * 144, 550 + (i // 10) * 95, 0)
    t = Tile((157, 204), 1.2, "boot")
    for i in range(-200, 158, 14):
        for y in (0, 204):
            line = (t.at(i, y), t.at(i + 204, 204 - y))
            t.ink.line(line, fill="#292c30", width=3)
            ImageDraw.Draw(t.layers[1]).line(line, fill=175, width=3)
    for x in (11, 146):
        for y in (12, 192):
            t.screw(x, y)
    rng = np.random.default_rng(30)
    for x, y in rng.normal((79, 93), (21, 35), (70, 2)):
        t.line(x, y, x + 3, y + int(rng.integers(3, 26)), 1, "#42433f")
    place("tread", t, 1184, 756)
    t = Tile((137, 207), 1.2, "enamel")
    for x in (16, 121):
        for y in (19, 97, 192):
            t.screw(x, y)
    for x in range(30, 120, 19):
        for y in range(36, 97, 19):
            t.box(x, y, 13, 13, "#646863", 163, 7)
            t.box(x, y, 10, 10, BLACK, 55, 5, ao=97)
    place("pedal", t, 1396, 755)
    t = Tile((66, 265), 1.45, "frame")
    t.text(33, 39, "PEDALS", 11)
    t.text(33, 23, "ADJ", 10)
    for i in range(15):
        t.line(10, 87 + i * 10, 17 if i % 2 else 21, 87 + i * 10)
    for x in (9, 57):
        for y in (9, 256):
            t.screw(x, y)
    t.layers = [im.transpose(Image.Transpose.ROTATE_90) for im in t.layers]
    place("adjust", t, 0, 860)


def console_maps(tiles):
    rng = np.random.default_rng(30)
    image = Image.new("RGB", (4096, 2048), FINISH["frame"][0])
    maps = [
        image,
        Image.new("RGB", image.size, (128, 128, 255)),
        Image.new("L", image.size, 255),
        Image.new("RGBA", image.size, (2, 2, 2, 54)),
    ]
    coords = {}
    bounds = []

    def place(name, tile, left, top, row=1024):
        w, h = tile.layers[0].size
        x, y = left + 8, row + top + 8
        assert x + w + 8 <= 4096 and y + h + 8 <= row + 1024
        for other, a, b, c, d in bounds:
            assert x >= c or x + w + 16 <= a or y >= d or y + h + 16 <= b, (name, other)
        bounds.append((name, x, y, x + w + 16, y + h + 16))
        for atlas, layer in zip(maps, tile.maps(rng)):
            padded = np.pad(np.asarray(layer), [(8, 8), (8, 8)] + [(0, 0)] * (len(layer.getbands()) > 1), mode="edge")
            atlas.paste(Image.fromarray(padded), (x - 8, y - 8))
        coords[name] = (np.array([x, 2048 - y - h]), np.array([w, h]))

    for i, name in enumerate(PANELS):
        t = Tile((240, GATE_LENGTH if name == "gate" else 196), 2.4, "enamel")
        t.panel(name)
        place(name, t, *[(592, 0), (592, 496), (1184, 0), (0, 0)][i])
    t = Tile((1080, 451), 1, "frame")
    for x in (115, 386, 656, 926):
        t.box(x, 230, 252, 397, "#1d2428", 74, 25)
        t.box(x, 230, 246, 391, "#25292c", 120, 24)
        for u in (-100, 100):
            for v in (56, 403):
                t.screw(x + u, v, 6)
    place("cheek", t, 1776, 0)
    t = Tile((1090, 103), 1, "frame")
    for x in range(41, 1090, 97):
        t.screw(x, 85, 5)
        t.box(x, 49, 74, 39, "#323c43", 85, 19, ao=137)
        t.box(x, 49, 68, 33, "#171e23", 57, 17, ao=83)
    place("brace", t, 1776, 475)
    t = Tile((78, 1090), 1, "enamel")
    for x in (11, 26, 59):
        t.box(x, 545, 3, 1090, BLACK, 64)
    for y in range(35, 1090, 95):
        t.screw(44, y, 5)
    t.layers = [im.transpose(Image.Transpose.ROTATE_90) for im in t.layers]
    place("sill", t, 1776, 600)
    t = Tile((158, 103), 2, "boot")
    for x in (10, 148):
        for y in (11, 92):
            t.screw(x, y)
    place("vent", t, 1776, 705)
    t = Tile((56, 244), 3.5, "bakelite")
    t.box(28, 180, 42, 100, BLACK, 86, 7)
    t.box(28, 180, 40, 98, "#1c1f22", 162, 6, (6, 6, 6, 109))
    for y in range(137, 226, 8):
        t.box(28, y, 34, 2, "#292d2e", 186, 1)
    for x in (5, 51):
        t.box(x, 122, 1.3, 244, BLACK, 80)
    t.layers = [im.transpose(Image.Transpose.ROTATE_90) for im in t.layers]
    place("palm", t, 3200, 596)
    for i, label in enumerate(["L", "R"]):
        t = Tile((44, 26), 4, "bakelite")
        t.text(22, 13, label, 12)
        for x in (6, 38):
            t.screw(x, 13, 2)
        place("lever_" + label.lower(), t, 1320, 496 + i * 130)
    t = Tile((69, 52), 3, "bakelite")
    for x, y in ((8, 43), (58, 9)):
        t.screw(x, y, 2)
    t.text(34, 9, "MIC", 6)
    place("thumb", t, 1512, 496)
    for i, name in enumerate(FINISH):
        place(name, Tile((140, 140), 2, name), 2888 + (i % 4) * 296, (i // 4) * 296)
    for name, (left, top) in zip(STARBOARD, [(2688, 0), (2688, 440), (3208, 530), (3208, 0)], strict=True):
        t = Tile((240, GATE_LENGTH if name == "trim_panel" else 196), 2.1, "enamel")
        t.panel(name)
        if name == "trim_panel":
            t.layers = [im.transpose(Image.Transpose.ROTATE_90) for im in t.layers]
        place(name, t, left, top, row=0)
    for i, label in enumerate(KEYS):
        t = Tile((26, 25), 4, "bakelite")
        t.box(13, 12.5, 26, 25, "#565853", 101, 4)
        t.box(13, 12.5, 25, 24, "#25292b", 142, 4)
        t.text(13, 12.5, label, 10 if len(label) == 1 else 8)
        place("ins_" + label, t, 2110 + i % 6 * 120, 705 + i // 6 * 120)
    t = Tile((70, 49), 4, "enamel")
    t.screw(32, 10, 2)
    t.screw(38, 39, 2)
    t.text(11, 10, "NWS", 5)
    place("faceplate", t, 3740, 530, row=0)
    instruments(place, tiles)
    return maps, coords
