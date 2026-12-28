"""Surface response at skin texels, in metres aft, starboard and up."""

from functools import lru_cache

import numpy as np
from panel_plan import BODY, FIN, HATCHES, WING, fin, hook_seam, spars, wing
from panels import mesh
from scipy.ndimage import map_coordinates
from scipy.spatial import cKDTree
from skimage.measure import find_contours


def smooth(x):
    t = np.clip(x, 0, 1)
    return t * t * (3 - 2 * t)


def band(x, radius):
    return np.exp(-(x / radius) ** 2)


NOISE = np.random.default_rng(30).standard_normal((101, 101, 101), dtype=np.float32)


def grain_at(points, scale):
    return map_coordinates(NOISE, points.T * scale, order=1, mode="grid-wrap").clip(-1, 1)


@lru_cache
def contact():
    """Trace the fitted shell where the 6 mm-deep lower skin meets the aircraft."""
    lower, upper = mesh["FuelTank|v"].reshape(2, 90, 113, 3)
    (contour,) = find_contours(upper[:, :, 2] - lower[:, :, 2], 0.006)
    edge = np.array([map_coordinates(c, contour.T, order=1) for c in upper.transpose(2, 0, 1)[:2]])
    length = np.r_[0, np.cumsum(np.hypot(*np.diff(edge)))]
    count = round(length[-1] / 0.15)
    run = np.linspace(0, length[-1], count * 100, endpoint=False)
    points = np.column_stack([np.interp(run, length, c) for c in edge])
    tangent = np.roll(points, -4, axis=0) - np.roll(points, 4, axis=0)
    inward = np.column_stack((tangent[:, 1], -tangent[:, 0]))
    return cKDTree(points), inward


def bay_edge(name, s, y, z):
    nose = name == "Cockpit_shell" or "_N_" in name
    if nose:
        along, side = s, y
        start, split, end, lower, upper = 4.20, 4.86, 6.13, -0.22, 0.22
    else:
        along, side = s + 0.045 * (z + 0.663), abs(y)
        start, split, end, lower, upper = 6.92, 8.70, 9.30, 0.325, 1.102
    bias = 0.018 * np.maximum(upper - 0.13 - side, 0)
    ends = np.minimum(along - start + bias, end - along - bias)
    rails = np.minimum(side - lower, upper - side)
    distance = abs(np.minimum(ends, rails))
    if name.startswith(("Door_", "Cover_")):
        distance = np.minimum(distance, abs(along - split - bias))
    return np.where(z < -0.39, distance, np.inf)


class Detail:
    def __init__(self, count):
        self.heads = np.zeros(count, np.float32)
        self.streak = np.zeros_like(self.heads)
        self.wash = np.zeros_like(self.heads)
        self.heat = np.zeros_like(self.heads)
        self.rub = np.zeros_like(self.heads)
        self.cover = np.zeros_like(self.heads)
        self.lip = np.zeros_like(self.heads)
        self.panel = np.zeros_like(self.heads)
        self.height = np.zeros_like(self.heads)
        self.metal = np.full_like(self.heads, 0.05)
        self.gloss = np.full_like(self.heads, 0.42)
        self.tint = np.ones_like(self.heads)
        self.lift = np.zeros_like(self.heads)
        self.shoulder = 0
        self.density = 193

    def exhaust(self, aft, across, length, width, strength):
        t = np.clip(aft / length, 0, 1)
        spread = width * (.72 + .8 * t)
        cross = across / spread
        core = .62 * np.exp(-cross ** 2) + .38 * np.exp(-((cross + .18) / .43) ** 2)
        plume = strength * smooth(t * 6) * (1 - smooth(t)) * core
        self.heat += plume
        self.wash += .55 * plume

    def wake(self, aft, across, length, width, on, weight=1):
        i = np.flatnonzero(on & (aft > 0) & (aft < length) & (np.abs(across) < width * 2))
        t, x = aft[i] / length, across[i] / width
        path = x - .07 * np.sin(5 * t + 1.2) * t
        flow = np.exp(-(path / (.36 + .7 * t)) ** 2) + .47 * np.exp(-((path + .13) / (.12 + .14 * t)) ** 2)
        self.wash[i] += weight * flow * smooth(t * 10) * (1 - t) ** .85

    def rivets(self, offset, run, on, pitch=.145, weight=1):
        i = np.flatnonzero(on & (np.abs(offset) < .045))
        if not len(i):
            return
        d = np.hypot(offset[i], (run[i] + pitch / 2) % pitch - pitch / 2)
        head = np.exp(-.5 * (d / .007) ** 2)
        self.heads[i] = np.maximum(self.heads[i], weight * head)

    def hatch(self, u, v, w, h, radius, on):
        i = np.flatnonzero(on & (np.abs(u) < w + .09) & (np.abs(v) < h + .09))
        if not len(i):
            return
        x, y = np.abs(u[i]), np.abs(v[i])
        a, b = w - radius, h - radius
        dx, dy = x - a, y - b
        d = np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) + np.minimum(np.maximum(dx, dy), 0) - radius
        self.cover[i] = np.maximum(self.cover[i], smooth(.5 - d * self.density))
        self.lip[i] = np.maximum(self.lip[i], np.exp(-((d + .031) / .016) ** 2))
        touch = np.exp(-((u[i] - w) / .16) ** 2 - ((v[i] + .13 * h) / .18) ** 2)
        self.rub[i] = np.maximum(self.rub[i], touch * (.56 + .44 * np.cos(23 * v[i] + 8 * u[i])))
        r = max(radius - .052, .005)
        turn = np.arctan2(np.maximum(dx, 0), np.maximum(dy, 0))
        along = np.minimum(x, a) + turn * r + np.maximum(b - y, 0)
        quadrant = a + b + r * np.pi / 2
        pitch = quadrant / max(2, round(quadrant / .14))
        dist = np.hypot(d + .052, (along + pitch / 2) % pitch - pitch / 2)
        self.heads[i] = np.maximum(self.heads[i], 1.16 * np.exp(-.5 * (dist / .008) ** 2))

    def trail(self, aft, across, length, width, on, strength=1):
        i = np.flatnonzero(on & (aft >= 0) & (aft < length) & (np.abs(across) < width * 3))
        t, x = aft[i] / length, across[i] / width
        spread = .43 + .73 * t
        flow = .62 * np.exp(-(x / spread) ** 2) + .38 * np.exp(-((x - .17) / (.13 + .17 * t)) ** 2)
        self.streak[i] += strength * flow * smooth(t * 26) * (1 - t) ** 1.23

    def mounts(self, s, span, top, fitted):
        r = np.hypot(abs(s - 7.875) - 1.245, span - 0.74)
        pad = smooth((0.066 - r) / 0.014) * top
        self.metal += 0.31 * pad
        self.gloss += 0.09 * pad
        self.height -= 0.17 * band(r - 0.055, 0.007) * top
        self.tint -= 0.095 * pad
        if fitted:
            self.lift += 3 * pad
            self.heads += 0.88 * band(r, 0.017) * top
            self.height += 0.13 * pad

    def tank(self, s, y, z):
        tree, inward = contact()
        p = np.column_stack((s, y))
        d, index = tree.query(p)
        inside = np.einsum("ij,ij->i", p - tree.data[index], inward[index]) > 0
        d = np.where(inside, d, -d) - 0.017
        gap = band(d - 0.006, 0.010)
        lip = smooth((d - 0.010) / 0.018) * smooth((0.067 - d) / 0.022)
        contact_wash = band(d - 0.016, 0.025) * smooth((d + 0.014) / 0.024)
        self.tint *= 1 - 0.032 * smooth((d - 0.018) / 0.046) - 0.095 * gap
        shoulder = np.maximum(smooth((6.94 - s) / 0.58), smooth((abs(y) - 0.92) / 0.31))
        self.shoulder = shoulder * (4.8 * lip - 3.3 * contact_wash)
        self.wash += (1.26 + 0.57 * shoulder) * contact_wash
        self.height += 0.075 * lip - 0.33 * gap
        self.gloss += 0.027 * lip - 0.086 * gap - 0.032 * smooth(d / 0.04)
        self.heads += 0.92 * band(d - 0.036, 0.009) * band(((index + 50) % 100 - 50) * 0.0015, 0.010)
        self.mounts(s, abs(y), z > 0, True)
        cap = np.hypot(s - 7.36, y + 0.76)
        self.cover += smooth((0.095 - cap) / 0.009)
        self.lip += band(cap - 0.082, 0.010)
        self.metal += 0.29 * self.cover
        self.lift += 8 * self.cover
        self.trail(s - 7.45, y + 0.76, 0.4, 0.038, y < 0, 0.45)
        seam = np.minimum(abs(s - 7.01), abs(s - 8.71))
        self.panel += np.where(s < 7.01, 0.023, np.where(s > 8.71, -0.026, 0))
        return np.minimum(np.where(d > 0.065, seam, np.inf), abs(cap - 0.095))

    def access(self, name, s, y, z):
        span = abs(y)
        for key, h in HATCHES.items():
            if key in ("B", "C", "J", "V") or not name.startswith(h.parts):
                continue
            u = s - h.s
            if h.view == "side":
                on = span > (0 if h.parts == FIN else 0.5)
                if h.port_only:
                    on &= y < 0
                v = z - h.offset
            else:
                on = z > 0.15 if h.view == "top" else z < -0.35
                if h.parts == WING:
                    on = (wing.local(span, z)[1] > 0) == (h.view == "top")
                if key == "D":
                    on = z > 0.37 + (span - 0.88) * np.tan(np.radians(4))
                v = span - h.offset
            if key == "P":
                self.wake(u - 0.12, v, 0.77, 0.082, on, 1.04)
                continue
            if key in ("D", "F", "T"):
                r = np.hypot(u, v)
                self.cover += on * smooth((h.radius - r) * self.density)
                self.heads += on * band(r - h.radius + 0.028, 0.008) * band(np.minimum(abs(u), abs(v)), 0.008)
                if key in ("F", "T"):
                    self.rub += on * band(r - h.radius, 0.052) * band(v + 0.036, 0.09)
                    self.trail(u - h.radius + 0.028, v, 0.68 if key == "F" else 0.41, 0.052, on, 0.91)
                    self.trail(u, v - h.radius + 0.028, 0.31, 0.019, on, 0.74)
            else:
                self.hatch(u, v, h.length / 2, h.width / 2, h.radius, on)
            if key in ("E", "H", "M", "N", "R"):
                self.trail(u - h.length / 2, abs(v) - h.width * 0.23, 0.34, 0.024, on, 0.65)

    def wing_box(self, s, span, strip, top):
        root, split, tip = 1.5, 2.8, 3.97
        forward, aft = spars(s, span)
        leading = s - strip
        inside = (span >= root) & (span <= tip)
        self.panel += np.where(span < split, np.where(aft < 0, 0.022, -0.021), -0.008)
        self.panel[inside & (forward < 0)] = -0.005
        self.panel[span > tip] = 0.008
        self.panel[leading < 0] = -0.028
        self.rivets(span - split + 0.026, s - 8.23, (leading > 0.08) & (s < 10.92), 0.14)
        self.rivets(aft + 0.028, span - 1.62, (span > 1.53) & (span < 2.75), 0.14)
        self.rivets(leading - 0.037, span - 1.51, inside, 0.12, 0.81)
        for index, length, width in ((3, 0.53, 0.032), (9, 0.32, 0.021), (15, 0.49, 0.041)):
            self.trail(leading - 0.037, span - (1.51 + index * 0.12), length, width, top, 0.78)
        for index, length in ((1, 0.29), (4, 0.81), (5, 0.46)):
            self.trail(aft + 0.028, span - (1.62 + index * 0.14), length, 0.036, top, 0.84)

    def sheets(self, name, s, span, z):
        if name.startswith(WING + FIN):
            main = name.startswith(WING)
            surface = wing if main else fin
            station, height = surface.local(span, z)
            leading, trailing, _ = surface.at(station)
            strip = leading + np.minimum(0.12 * (trailing - leading), 0.40 if main else 0.23)
            if main:
                self.wing_box(s, span, strip, height > 0)
            else:
                self.panel += np.where(z < 1.8, -0.016, 0.012)
                self.rivets(z - 1.766, s, (s > strip + 0.08) & (s < 12.4), 0.15, 0.73)
                self.rivets(s - strip - 0.034, z, (z > 0.86) & (z < 1.68), 0.125, 0.76)
                self.panel[s < strip] = -0.028
        elif name.startswith(BODY):
            upper = z > 0.5
            spine = (s > 6.48) & (s < 11.86) & upper
            self.panel[spine & (span < 0.4)] = -0.014
            self.rivets(span - 0.43, s, spine & (s > 7.33) & (s < 10.43), 0.15, 0.83)
            self.rivets(s - 9.46, span, upper & (span > 0.48) & (span < 1.02), 0.14)
            self.rivets(s - 11.89, span, (z > 0.33) & (span > 0.27) & (span < 1.0), 0.13)
            self.rivets(s - 13.23, z, (span > 0.91) & (abs(z) < 0.34), 0.13, 0.84)
            self.rivets(s - 3.15, z, (span > 0.55) & (z < 0.10) & (z > -0.37), 0.125, 0.72)
            self.mounts(s, span, z > 0.3, False)
        elif name.startswith("Elevon"):
            self.panel += -0.024 if "Inner" in name else 0.016
            station, height = wing.local(span, z)
            leading, trailing, _ = wing.at(station)
            aft = s - (leading + wing.h * (trailing - leading) + 0.018)
            self.wash += 0.86 * band(aft, 0.068)
            drive = HATCHES["M" if "Inner" in name else "N"]
            self.wake(aft, span - drive.offset, 0.82, 0.063, height > 0, 1.12)
            self.trail(aft, span - drive.offset + 0.06, 0.39, 0.022, height > 0, 0.81)
        elif name.startswith(("Door_", "Cover_", "Canard_", "Rudder", "Airbrake")):
            self.panel -= 0.019

    def draw(self, name, points, joint, hatch):
        s, y, z = points.T
        span = abs(y)
        if name == "FuelTank":
            joint = self.tank(s, y, z)
            hatch = np.full_like(s, np.inf)
        else:
            self.sheets(name, s, span, z)
            self.access(name, s, y, z)
        mottling = grain_at(points, 8)
        grain = grain_at(points, 96)
        width = 0.010 + 0.002 * mottling
        cut = np.maximum(band(joint, width), 0.68 * band(hatch, 0.007))
        stain = np.maximum(band(joint, 0.033), 0.64 * band(hatch, 0.018))
        seam = (0.64 * cut + 0.36 * stain) * (0.84 + 0.16 * mottling + 0.08 * grain)
        if name in ("Cockpit_shell", "Centre_shell") or name.startswith(("Door_", "Cover_")):
            gap = bay_edge(name, s, y, z)
            self.tint *= 1 - 0.095 * band(gap, 0.010)
        if name == "Hook_fairing":
            cut = hook_seam(s)
            seam = 0.91 * cut
        if name.startswith("Aft_skin"):
            seam = np.maximum(seam * 0.75, 0.42 * band(s - 13.59, 0.013))
            hot = smooth((s - 13.26) / 0.40)
            temper = smooth((s - 13.43) / 0.22)
            self.metal += 0.61 * hot
            self.gloss += 0.11 * hot
            self.heat += 0.82 * hot * (1 - temper)
            self.tint *= 1 - 0.20 * hot
            self.wash += 0.72 * hot * (0.64 + 0.36 * band(s - 13.57, 0.09))
        if name == "Gun_R_Skin":
            self.exhaust(s - 5.58, abs(y - 0.638) - 0.024, 0.51, 0.044, 0.95)
        if name.startswith("Afterbody"):
            self.exhaust(s - 12.54, z + 0.12, 0.74, 0.073, (span > 0.94) * 0.85)
            self.wash += smooth((s - 12.78) / 0.48) * (0.36 + 0.44 * band(span - 0.59, 0.19))
        if name.startswith(WING):
            top = wing.local(span, z)[1] > 0
            self.rub += 0.43 * top * band(s - 7.26, 0.75) * band(y + 1.43, 0.165)
            self.wash += (~top) * band(span - 2.05, 0.093) * band(s - 9.85, 0.32) * 0.42
        if name.startswith(("Door_", "Cover_", "Intake_")):
            self.wash += 0.32 * smooth((-z - 0.45) / 0.22) * band(s - 8.93, 0.85)
        if name.startswith("Airbrake_"):
            self.wake(s - 10.64, span - 0.52, 0.73, 0.049, s > 10.64, 0.93)
            self.wake(s - 10.64, span - 0.85, 0.43, 0.037, s > 10.64, 0.66)
        wear = 0.72 + 0.19 * mottling + 0.12 * grain
        dirt = wear * (0.132 * self.streak + 0.102 * self.wash)
        if name not in ("FuelTank", "Hook_fairing"):
            patch = grain_at(points, 2.7)
            flow = grain_at(points, np.array([[3], [37], [31]]))
            edge = np.maximum(band(joint, 0.082), band(hatch, 0.046))
            deposit = (0.55 + 0.29 * patch + 0.21 * mottling + 0.18 * flow).clip(0, 1)
            dirt *= 1.26 + 0.37 * flow
            dirt += edge * deposit * (0.072 + 0.016 * grain)
            self.panel *= 1.85
            self.panel += (0.018 * patch + 0.008 * flow) * (0.52 + edge)
            if name.startswith(WING):
                blemish = 0.23 * mottling + 0.12 * flow
                for x, across, length, width, shade in (
                    (8.68, -1.93, 0.21, 0.19, -0.051),
                    (9.56, 3.11, 0.16, 0.14, 0.028),
                    (10.17, -2.49, 0.26, 0.15, 0.018),
                    (10.51, 2.71, 0.21, 0.085, 0.024),
                ):
                    radius = np.hypot(((s - x) / length) ** 2, ((y - across) / width) ** 2)
                    self.panel += top * shade * smooth((1.52 + blemish - radius) / 1.44)
        rub = wear * self.rub
        self.height += -0.21 * cut - 0.066 * self.cover + 0.052 * self.lip
        self.gloss += 2.45 * self.panel + 0.041 * self.heads - 0.09 * seam - 0.046 * self.cover
        self.gloss += 0.075 * self.lip - dirt + 0.10 * rub - 0.1 * self.heat + 0.012 * grain
        self.heat *= wear
        self.tint *= 1 - 0.035 * self.cover + 0.028 * self.lip - 0.087 * self.heads
        self.tint *= 1 - 0.188 * seam
        self.panel += 0.009 * mottling + 0.010 * grain
        self.rub = rub
        self.dirt = dirt
        self.lift += self.heads * 1.8

    def colour(self, key, rgb):
        tone, dirt, rub = self.panel, self.dirt, self.rub
        lift = self.lift
        if key == "bdf":
            tone = 0.76 * tone
            dirt = 0.82 * dirt + 0.024 * self.wash
        elif key == "pala":
            tone = 1.14 * tone
            dirt = 0.66 * dirt
            lift = lift + 6.6 * rub + 2.1 * self.heads + self.shoulder
        elif key == "navy":
            tone = 0.93 * tone
            dirt = 0.76 * dirt + 0.037 * self.streak
            lift = lift + 3.5 * rub + 0.97 * self.lip
        elif key == "blue_reef":
            tone = 0.54 * tone
            dirt = 0.43 * dirt + 0.021 * self.wash
            rub = 0.65 * rub
        elif key == "flight_test":
            tone = 0.36 * tone
            dirt = 0.24 * dirt + 0.014 * self.streak
            rub = 0.32 * rub
        tint = self.tint * (1 + tone) * (1 - dirt + 0.055 * rub) * (1 - 0.12 * self.heat)
        return rgb * (tint[:, None] + self.heat[:, None] * (0.18, 0.044, -0.12)) + lift[:, None]
