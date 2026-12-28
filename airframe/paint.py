import argparse
import json
from pathlib import Path

import numpy as np
from designs import D
from draw_panels import Drawing
from panel_plan import wing as main_wing
from panels import base, mesh, size, spec, texels
from PIL import Image
from scipy.ndimage import distance_transform_edt, map_coordinates
from shape import Lobe, Surf
from surface import Surface, byte, tail_weight

recipes = base / "liveries"
output = base.parent / "unity" / "Airframe" / "liveries"
trunk = Lobe(D["trunk"], D["trunk_cols"], D["trunk_const"], 0.25)
canard = Surf(D["surfaces"]["canard"])


def linear(hex_colour):
    rgb = np.frombuffer(bytes.fromhex(hex_colour), np.uint8).astype(np.float32) / 255
    return np.where(rgb < 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)


def srgb(colour):
    rgb = np.where(colour < 0.0031308, 12.92 * colour, 1.055 * colour ** (1 / 2.4) - 0.055)
    return (np.clip(rgb, 0, 1) * 255).round().astype(np.uint8)


def edge(distance, radius=0.008):
    t = np.clip(0.5 + distance / (2 * radius), 0, 1)
    return t * t * (3 - 2 * t)


def trident(s, z):
    x = abs(s - 12.255)
    h = z - 2.22
    shaft = np.minimum.reduce([0.023 - x, h + 0.33, 0.30 - h])
    point = np.minimum.reduce([0.058 - 0.48 * (h - 0.21) - x, h - 0.21, 0.33 - h])
    tine = np.minimum.reduce([0.022 - abs(x - 0.187), h + 0.030, 0.17 - h])
    barb = np.minimum.reduce([0.051 - 0.41 * (h - 0.13) - abs(x - 0.187), h - 0.13, 0.25 - h])
    arc = np.minimum(0.022 - abs(np.hypot(x, h + 0.028) - 0.187), -0.019 - h)
    ring = 0.009 - abs(np.hypot(x, h) - 0.368)
    return np.maximum.reduce([shaft, point, tine, barb, arc, ring])


def badge(rgb, x, h, width, faction):
    region = (abs(x) < width * 0.55) & (abs(h) < width * 0.55)
    if not region.any():
        return
    ink = rgb[region]
    x, h = x[region] / width, h[region] / width
    u = abs(x)

    def fill(distance, colour):
        ink[:] += edge(distance * width, 0.005)[:, None] * (linear(colour) - ink)

    if faction == "BDF":
        shield = np.minimum.reduce([0.218 + 0.10 * h - u, h + 0.265 - 0.88 * u, 0.179 + 0.30 * u - h])
        bars = np.minimum.reduce([u - 0.259 - 0.10 * h, 0.441 + 0.36 * h - u, 0.135 - abs(h)])
        fill(np.maximum(shield, bars) + 0.021, "101921")
        fill(shield, "124477")
        fill(np.minimum(shield, 0.114 - abs(h - 0.36 * x - 0.015)), "47751e")
        fill(np.minimum.reduce([0.18 - x, x - 0.054, 0.047 - abs(h - 0.155) - (0.18 - x) * 0.37]), "e5e7dc")
        for offset, colour in [(0.101, "edece4"), (0, "47751e"), (-0.101, "124477")]:
            fill(np.minimum(bars, 0.034 - abs(h - offset)), colour)
    else:
        r = np.hypot(x, h)
        angle = (np.arctan2(x, h) + np.pi / 3) % (2 * np.pi / 3) - np.pi / 3
        v, w = r * np.cos(angle), r * abs(np.sin(angle))
        ring = np.minimum(0.041 - abs(r - 0.376), w - 0.066)
        points = np.minimum(v - 0.391, (0.487 - v) * 0.56 - w)
        delta = np.minimum(0.162 - h, 0.5 * (h + 0.312) - 0.866 * u)
        fill(np.maximum.reduce([ring, points, delta]) + 0.022, "180f17")
        fill(np.maximum(ring, delta), "92171d")
        fill(points, "efe9e1")
        for row, count in enumerate([3, 2, 1]):
            z = h - 0.038 + row * 0.131
            centre = np.round(x / 0.151 - (count - 1) / 2) + (count - 1) / 2
            dx = x - 0.151 * np.clip(centre, -(count - 1) / 2, (count - 1) / 2)
            fill(np.minimum(z, 0.5 * (0.113 - z) - 0.866 * abs(dx)), "efe9e1")
    rgb[region] = ink


letters = {
    " ": [0, 0, 0, 0, 0, 0, 0],
    "A": [14, 17, 17, 31, 17, 17, 17],
    "C": [15, 16, 16, 16, 16, 16, 15],
    "E": [31, 16, 16, 30, 16, 16, 31],
    "L": [16, 16, 16, 16, 16, 16, 31],
    "N": [17, 25, 25, 21, 19, 19, 17],
    "O": [14, 17, 17, 17, 17, 17, 14],
    "P": [30, 17, 17, 30, 16, 16, 16],
    "R": [30, 17, 17, 30, 20, 18, 17],
    "S": [15, 16, 16, 14, 1, 1, 30],
    "T": [31, 4, 4, 4, 4, 4, 4],
    "U": [17, 17, 17, 17, 17, 17, 14],
}


def lettering(text, x, h, width):
    rows = np.array([letters[c] for c in text]).T
    glyphs = ((rows[:, :, None] << 1) >> np.arange(5, -1, -1)) & 1
    grid = np.pad(glyphs.reshape(7, -1)[:, :-1], 1).astype(float)
    scale = (grid.shape[1] - 2) / width
    return map_coordinates(grid, [4 - h * scale, (grid.shape[1] - 1) / 2 + x * scale], order=1)


def modex(s, y, z, placement):
    along, up, width = placement
    pitch = width / 3
    x = (along - s) * np.sign(y) / pitch
    h = abs(z - up) / pitch
    u = abs(abs(x) - 1)
    outer = np.minimum.reduce([0.420 - u, 0.580 - h, 0.870 - u - h])
    inner = np.minimum.reduce([0.202 - u, 0.386 - h, 0.543 - u - h])
    zero = np.minimum(outer, -inner)
    bars = np.minimum(0.385 - abs(x), 0.097 - np.minimum(h, abs(h - 0.483)))
    stem = np.minimum(0.105 - abs(x - 0.280), 0.535 - h)
    three = np.minimum(np.maximum(bars, stem), 0.849 - x - h)
    return pitch * np.minimum(np.maximum(zero, three), np.minimum(u, abs(x)) - 0.022)


def base_colour(scheme):
    scale = 1 if scheme.get("pattern") == "splinter" else scheme.get("brightness", 1)
    return linear(scheme["top"]) * scale


def wing_mark(height, along, across):
    return np.where(height < 0, 8.18, along), np.where(height < 0, 2.24, across)


def tail_metal(points):
    s, y, z = points.T
    field = np.random.default_rng(231).standard_normal((32, 32, 32))

    def grain(scales):
        return map_coordinates(field, (points / scales).T, order=1, mode="grid-wrap")

    cloud = grain([0.065, 0.047, 0.046])
    brush = grain([0.056, 0.006, 0.012])
    fine = grain(0.004)
    distance = np.hypot(0.51 - abs(y), z) - 0.447
    aft = edge(s - 13.82 + 0.026 * cloud, 0.15)
    hot = edge(0.083 - distance + 0.018 * cloud, 0.092)
    heat = edge(s - 13.987 + 0.12 * hot + 0.036 * cloud + 0.009 * brush, 0.112)
    soot = edge(0.047 - distance + 0.009 * cloud, 0.049)
    streak = edge(-z - 0.04, 0.021) * edge(z + 0.14, 0.082) * edge(0.028 - abs(y), 0.023)
    metal = linear("474344") + aft[:, None] * (linear("584234") - linear("474344"))
    metal += heat[:, None] * (linear("393743") - metal)
    tint = 1 + 0.15 * cloud + 0.13 * brush + 0.07 * fine
    return metal * ((1 - 0.55 * soot) * (1 - 0.77 * streak) * tint)[:, None]


def paint(name, points, scheme):
    s, y, z = points.T
    span = abs(y)
    wing = name.startswith(("Wing", "Trailing_Wing", "Elevon")) or name in ("Pylon_L3_visible", "Pylon_R3_visible")
    fin = name.startswith(("Fin", "Trailing_Fin", "Rudder"))
    fore = name.startswith("Canard")
    faction = scheme.get("faction")
    navy = "demarcation" in scheme
    pattern = scheme.get("pattern")
    scale = scheme.get("brightness", 1)
    rgb = np.tile(base_colour(scheme), (len(points), 1))

    def layer(distance, colour, radius=0.008, gain=1):
        rgb[:] += edge(distance, radius)[:, None] * (linear(colour) * gain - rgb)

    if name == "Gun_R_Skin":
        rgb[:] = linear(scheme["belly"]) * scale
        layer(5.655 - s, scheme["heat"])
        layer(0.009 - abs(s - 5.708), scheme["top"], gain=scale)
        h = span - 0.638
        joint = np.maximum(abs(s - 6.296) - 0.123, abs(h) - 0.065)
        layer(0.003 - abs(joint), "20272f", 0.004)
        layer(np.minimum(0.039 - abs(s - 5.94), 0.013 - abs(h)), "c8964c", 0.004)
        layer(np.minimum(0.024 - abs(s - 5.94), 0.004 - abs(h)), "332b28", 0.003)
        for x in (5.665, 6.102, 6.44):
            layer(0.006 - np.hypot(s - x, abs(h) - 0.039), "252a30", 0.004)
        soot = np.exp(-np.maximum(0, s - 5.62) * 6 - ((abs(h) - 0.023) / 0.029)**2)
        rgb *= (1 - 0.52 * soot[:, None])
        return srgb(rgb)
    if name in ("Pod_L_Skin", "Pod_R_Skin"):
        x, h = span - 0.638, z + 0.849
        arc = np.arctan2(h, abs(x))
        rgb[:] = linear("404a55") * 0.83 + linear(scheme["top"]) * (0.17 * scale)
        layer(4.91 - s, "333e4a")
        layer(s - 6.31, "353e48")
        layer(0.021 - abs(s - 5.135), scheme["top"], gain=scale)
        layer(0.006 - abs(s - 5.185), scheme["belly"], gain=scale)
        for joint in (4.954, 5.096, 5.286, 6.294, 6.573):
            aft = s - joint
            dirt = np.exp(-np.maximum(0, aft)*14) * (aft > 0)
            rgb *= 1 - (dirt * (0.12 + 0.08 * np.cos(arc * 34)))[:, None]
            layer(0.003 - abs(aft - 0.008), "71777a", 0.005)
            dot = np.hypot(aft - 0.026, 0.192*np.sin(arc*12)/12)
            layer(0.005 - dot, "10171d", 0.004)
        for pos, width in [(5.542, 0.129), (5.938, 0.19), (6.195, 0.038)]:
            border = np.maximum(abs(s-pos)-width, abs(h)-0.065)
            layer(0.0035-abs(border), "18202a", 0.005)
            layer(0.0025-abs(border+0.007), "64717b", 0.004)
            pitch = (s - pos + 0.026) % 0.052 - 0.026
            fastener = np.hypot(pitch, abs(h)-0.05)
            layer(np.minimum(0.005-fastener, width-abs(s-pos)), "9e9c90", 0.004)
        layer(np.minimum(0.067 - abs(s-5.004), 0.031 - abs(h)), "d3cec1", 0.003)
        layer(np.minimum(0.059 - abs(s-5.004), 0.023 - abs(h)), "302426", 0.003)
        layer(np.minimum(0.052 - abs(s-5.004), 0.009 - abs(h-0.01)), "ab4835", 0.003)
        layer(np.minimum(0.038 - abs(s-5.004), 0.004 - abs(h+0.012)), "ddd5b9", 0.003)
        layer(np.minimum(0.009 - abs(h + 0.035), 0.044 - abs(s-5.358)), "d5ab5e", 0.004)
        layer(np.minimum(s-5.314, 0.026-abs(h + 0.035) - (s-5.314)), "d5ab5e", 0.004)
        glass = s < 4.578
        r = np.hypot(x, h)
        tint = np.clip(0.35 + 4*h - 2*x, 0, 1)
        reflection = edge(0.005 - abs(h+0.031-0.21*x), 0.008)
        lens = linear("693d39") + tint[:, None] * linear("b99161") + reflection[:, None] * linear("786d52")
        rgb[glass] = lens[glass] * (1 - 0.64 * edge(r[glass]-0.073, 0.008)[:, None])
        port = (4.748-s) * np.cos(0.863) + x * np.sin(0.863)
        offset = (s-4.748) * np.sin(0.863) + x * np.cos(0.863)
        for centre, radius, colour in [(0.026, 0.023, "e4a64c"), (-0.035, 0.028, "37869b")]:
            ring = np.hypot(offset, h-centre) / radius
            pane = (port > 0.187) & (ring < 1.05) & (s < 4.67)
            coat = 0.14 + 0.48 * np.exp(-((ring-0.73)/0.17)**2) + 0.3 * (h > centre)
            specular = np.exp(-((offset+0.007)**2 + (h-centre-0.009)**2) / 0.000035)
            rgb[pane] = (coat[:, None]*linear(colour) + specular[:, None]*linear("beddd4"))[pane]
        return srgb(rgb)
    if navy and not (wing or fore or fin):
        low, high = scheme["demarcation"]
        layer((low + high) / 2 - z, scheme["belly"], (high - low) / 2)
        if name.startswith(("Cockpit_shell", "Cheek_")):
            layer(modex(s, y, z, scheme["nose_number"]), scheme["number"], 0.005)
            along, up, width = scheme["rescue"]
            x, h = (along - s) * np.sign(y), z - up
            text = lettering("RESCUE", x, h, width)
            layer((text - 0.4) * 0.018, scheme["stencil"], 0.005)
    elif faction and (wing or fore):
        surface = main_wing if wing else canard
        station, height = surface.local(span, z)
        leading, trailing, _ = surface.at(station)
        if navy:
            if wing:
                rgb[:] = linear(scheme["belly"])
                for along, across in [(9.10, 1.76), (11.63, 2.08), (11.16, 3.30)]:
                    text = lettering("NO STEP", y - np.sign(y) * across, along - s, 0.285)
                    layer(np.minimum((text - 0.4) * 0.018, height), scheme["stencil"], 0.005)
        else:
            layer(-height, scheme["belly"])
            layer(leading + np.minimum(0.12 * (trailing - leading), 0.215 if wing else 0.070) - s, scheme["edge"])
        if wing:
            along, across, width = scheme["wing_badge"]
            along, across = wing_mark(height, along, across)
            x = (span - across) * np.sign(y * height)
            if faction == "BDF":
                x = np.where(y * height < 0, x, np.inf)
            badge(rgb, x, along - s, width, faction)
    elif faction and fin:
        along, up, width = scheme["fin_badge"]
        badge(rgb, (along - s) * np.sign(y), z - up, width, faction)
        if navy:
            layer(modex(s, y, z, scheme["fin_number"]), scheme["number"], 0.005)
            along, up, width = scheme["fin_word"]
            text = lettering("PALA", (along - s) * np.sign(y), z - up, width)
            layer((text - 0.4) * 0.018, scheme["stencil"], 0.005)
            strip = np.minimum(0.047 - abs(s - 10.12 - 1.038 * (z - 0.92)), 0.257 - abs(z - 1.45))
            layer(strip, "e8e8e2")
    elif faction:
        layer(-0.175 - z, scheme["belly"], 0.23)
        if name == "Cockpit_shell":
            triangle = np.minimum(z + 0.191, 0.5 * (-0.064 - z) - 0.866 * abs(s - 1.87))
            layer(np.minimum(0.008 - abs(triangle), span - 0.40), "d9d8d3", 0.005)
    else:
        grey = scale if pattern == "mist" else 1
        if wing:
            layer(0.22 - 0.035 * span - z, scheme["belly"], gain=scale)
        elif fore:
            layer(0.37 - z, scheme["belly"], gain=scale)
        elif not fin:
            layer(-0.175 - z, scheme["belly"], 0.23, scale)
        if pattern == "splinter":
            if fin:
                layer(10.88 + 0.91 * (z - 1) - s, scheme["fin_leading"], gain=scale)
                layer(s - 11.95 + 0.52 * (z - 1), scheme["fin"])
                layer(np.minimum(s - 13.23 + 0.45 * (z - 1.46), 2.50 - z), scheme["rudder"])
                layer(z - 2.88, scheme["tip"])
            else:
                q = s + 0.75 * np.maximum(z, 0)
                layer(1.065 - abs(q - 4.565 - 0.8 * y), scheme["teal"])
                layer(np.minimum(q - 7.25 - 0.4 * y, 10.6 - 0.95 * y - q), scheme["teal"])
                layer(np.minimum(q - 8.52 + 0.86 * y, 9.85 - 0.39 * y - q), scheme["shadow"])
                layer(0.55 - abs(q - 3.25 + 0.6 * y), scheme["shadow"])
                layer(np.minimum(q - 10.35 - 1.2 * y, 12.3 + 0.4 * y - q), scheme["aft"])
                layer(
                    np.minimum.reduce([q - 7.68 + 0.71 * y, 8.53 - 0.86 * y - q, -0.25 - y]), scheme["highlight"]
                )
                if wing:
                    layer(
                        np.minimum.reduce([s - 9.8 + 0.35 * span, 8.33 + 0.86 * span - s, span - 2.6]),
                        scheme["outer_dark"],
                    )
                    layer(
                        np.minimum.reduce([s - 10.75 + 0.36 * span, 8.80 + 0.9 * span - s, span - 3.20]),
                        scheme["outer_light"],
                    )
                elif fore:
                    layer(span - 2.09, scheme["canard"])
        elif pattern == "test":
            if wing:
                layer(np.maximum(span - 3.31, s - 11.04 + 0.15 * (span - 2.1)), scheme["outer"])
                layer(0.06 - abs(span - 3.22), scheme["wing_band"])
                layer(span - 4.24, scheme["wing_tip"])
            elif fore:
                layer(span - 1.74, scheme["canard"])
                layer(0.04 - abs(span - 1.69), scheme["canard_band"])
            elif fin:
                layer(z - 1.64, scheme["fin"])
                layer(z - 2.80, scheme["tip"])
                layer(0.05 - abs(z - 1.52), scheme["fin_band"])
            else:
                aft = s - scheme["spine_start"]
                spine = np.minimum.reduce(
                    [aft, scheme["spine_end"] - s, z - 0.26 - 0.060 * aft, 0.8 - 0.045 * aft - span]
                )
                layer(spine, scheme["nose"])
                layer(0.125 - abs(s - 12.885), scheme["tail_band"])
        elif fin:
            layer(z - 1.80, scheme["fin"], gain=scale)
            layer(z - 2.932, scheme["tip"], gain=scale)
        elif wing or fore:
            layer(span - (4.04 if wing else 2.14), scheme["tip"], gain=scale)
        else:
            layer(
                np.minimum(s - scheme["spine_start"], z - 0.43 - 0.054 * (s - 5.2)), scheme["spine"], gain=scale
            )
        if wing:
            _, height = main_wing.local(span, z)
            along, across = wing_mark(height, 9.78, 3.58)
            r = np.hypot(s - along, span - across)
            if "rim" in scheme:
                layer(0.318 - r, scheme["rim"])
            elif pattern == "splinter":
                layer(0.297 - r, scheme["roundel"][1])
            for radius, ink in zip([0.285, 0.205, 0.108], scheme["roundel"], strict=True):
                layer(radius - r, ink, gain=grey)
        elif fin:
            layer(trident(s, z), scheme["crest"], gain=grey)
        elif not fore and pattern != "splinter":
            sill = 0.052 + 0.153 * np.clip((s - 1.4) / 1.73, 0, 1) + 0.126 * np.maximum(0, s - 3.23) ** 2
            layer(z - sill, scheme["nose"], gain=grey)
    if name in ("Airbrake_R_visible", "Airbrake_L_visible"):
        x, t = s - 10.64, span - 0.688
        along = np.hypot((x - 0.12 + 0.046) % 0.092 - 0.046, abs(t) - 0.207)
        across = np.hypot((t + 0.04) % 0.08 - 0.04, abs(x - 0.56) - 0.50)
        heads = np.minimum(np.where((x > 0.09) & (x < 0.945), along, 1), np.where(abs(t) < 0.129, across, 1))
        layer(0.006 - heads, "161d23", 0.004)
        layer(0.003 - heads, "858681", 0.003)
        ink = "bcc3c5" if scheme["top"] in ("313031", "355569") else "30383d"
        text = lettering("NO STEP", y - np.sign(y) * 0.688, 11.57 - s, 0.24)
        layer((text - 0.4) * 0.017, ink, 0.004)
    if name.startswith("WingInner_"):
        grain = 0.44 * np.sin(72 * s + 67 * z) + 0.56 * np.cos(137 * s - 110 * z)
        border = np.minimum(0.605 - span, np.minimum(s - 5.58, 10.66 - s))
        height = 0.061 + 0.013 * grain - abs(z - 0.201)
        mask = np.minimum(border, height)
        layer(mask, "242930", 0.001)
        web = 0.012 - abs((s - 5.88) % 0.307 - 0.154)
        layer(np.minimum(mask, web), "505560", 0.004)
        layer(np.minimum(border, 0.005 - abs(height)), "54565a", 0.004)
    if name.startswith("Trailing_WingInner_"):
        ragged = 0.019 * np.sin(53 * s) + 0.012 * np.cos(139 * s + 22 * z)
        buried = np.minimum(1.073 - 0.11 * (s - 11.86) + ragged - span, s - 11.83)
        layer(buried, "303039", 0.015)
        web = 0.017 - abs((s - 11.91) % 0.226 - 0.113)
        layer(np.minimum(buried, web), "676d72", 0.006)
        layer(np.minimum(buried, 0.009 - abs(span - 0.656)), "83888a", 0.004)
        layer(0.012 - abs(buried), "484447", 0.008)
    if name.startswith("CanardStub"):
        layer(span - 1.338, "464b51", 0.005)
        layer(0.004 - abs(span - 1.337), "899197", 0.004)
        cap = np.hypot(s - 5.5541, span - 1.135)
        layer(np.minimum(0.039 - cap, z - 0.391), "545b61", 0.005)
        layer(np.minimum(0.028 - cap, z - 0.391), "959ca2", 0.004)
    if name == "Radome" and not navy:
        rgb[:] = linear(scheme["nose"]) * (scale if pattern == "mist" else 1)
    if name == "Canopy_frame":
        rgb[:] = base_colour(scheme)
    if not (wing or fore or fin) and name not in ("Radome", "Canopy_frame"):
        layer(s - 13.26, scheme["heat"])
        if name.startswith("Aft_skin"):
            layer(np.minimum(0.20 - span, s - 13.26), "56585a", 0.02)
            layer(np.minimum(span - 0.20, s - 13.59), "51585e", 0.042)
        lip = D["lip"]
        depth = s - lip["s"] - lip["ky"] * (span - lip["y"]) - lip["kz"] * (z - lip["z"])
        duct = (depth > 0.03) & (s < lip["s"] + lip["depth"] + 0.02) & (span > 0.68)
        if duct.any():
            inside = -trunk.field(s[duct], span[duct], z[duct])
            shadow = edge(inside - 0.022, 0.012) * edge(depth[duct] - 0.22, 0.19)
            rgb[duct] += shadow[:, None] * (linear("11171b") - rgb[duct])
    if name.startswith(("Beavertail", "Outlet_panel", "Aft_skin")):
        weight = tail_weight(name, points)
        hot = weight > 0
        rgb[hot] += weight[hot, None] * (tail_metal(points[hot]) - rgb[hot])
    return srgb(rgb)


def island_edges(name):
    uv = mesh[name + "|uv"] * [size, -size] + [0, size]
    xyz = mesh[name + "|v"][mesh[name + "|f"]]
    edges = np.array([[0, 1], [1, 2], [2, 0]])
    segments = uv[:, edges].reshape(-1, 2, 2)
    _, corners = np.unique(uv.reshape(-1, 2), axis=0, return_inverse=True)
    keys = np.sort(corners.reshape(-1, 3)[:, edges].reshape(-1, 2), axis=1)
    _, index, counts = np.unique(keys, axis=0, return_index=True, return_counts=True)
    border = index[counts == 1]
    a, b = segments[border].transpose(1, 0, 2)
    p, q = xyz[:, edges].reshape(-1, 2, 3)[border].transpose(1, 0, 2)
    steps = np.maximum(np.ceil(np.linalg.norm(b - a, axis=1) * 2).astype(int), 1)
    i = np.repeat(np.arange(len(steps)), steps)
    t = (np.arange(len(i)) + 0.5 - (steps.cumsum() - steps)[i]) / steps[i]
    tx, ty = np.clip(a[i] + t[:, None] * (b - a)[i], 0, size - 1).astype(int).T
    return ty, tx, p[i] + t[:, None] * (q - p)[i]


def recipe_for(key):
    recipe = "sea_mist" if key == "sea_mist_dark" else key
    scheme = json.loads((recipes / f"{recipe}.json").read_text())
    if key == "sea_mist_dark":
        scheme["brightness"] = 0.4
    return scheme


def bake(plans, folder):
    schemes = {key: recipe_for(key) for key in plans}
    maps = {key: np.full((size, size, 3), srgb(base_colour(scheme)), np.uint8) for key, scheme in schemes.items()}
    covered = np.zeros((size, size), bool)
    surface = Surface()

    def sample(name, row, col, points):
        covered[row, col] = True
        detail = None
        if not name.startswith(("Pod_", "Canopy_", "Pylon_", "Centreline_")):
            detail = surface.sample(name, row, col, points)
        for key, scheme in schemes.items():
            rgb = paint(name, points, scheme)
            if detail is not None:
                colour = detail.colour(key, rgb)
                if name.startswith(("Beavertail", "Outlet_panel", "Aft_skin")):
                    colour += tail_weight(name, points)[:, None] * (rgb - colour)
                rgb = byte(colour)
            maps[key][row, col] = rgb

    for name, part in spec["parts"].items():
        if name.startswith(("Screen_sill_", "Canopy_sill_", "Canopy_bow_")):
            continue
        if part["material"] == "Skin" or name == "Canopy_frame":
            for row, col, points in texels(name):
                sample(name, row, col, points)
            row, col, points = island_edges(name)
            fringe = ~covered[row, col]
            if fringe.any():
                sample(name, row[fringe], col[fringe], points[fringe])
    distance, index = distance_transform_edt(~covered, return_indices=True)
    bleed = (distance > 0) & (distance <= 10)
    nearest = index[0][bleed], index[1][bleed]
    del distance, index
    if any(key != "sea_mist_dark" for key in plans):
        destination = output.parent if folder.resolve() == output.resolve() else folder
        surface.save(destination, bleed, nearest)
    for key, atlas in maps.items():
        atlas[bleed] = atlas[nearest]
        path = folder / f"varun_livery_{key}.png"
        Image.fromarray(atlas).save(path)
        print(schemes[key]["name"], path, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("liveries", nargs="*")
    parser.add_argument("--output", type=Path, default=output)
    args = parser.parse_args()
    plans = args.liveries or sorted(path.stem for path in recipes.glob("*.json"))
    Drawing().check_hatches()
    args.output.mkdir(parents=True, exist_ok=True)
    bake(plans, args.output)
