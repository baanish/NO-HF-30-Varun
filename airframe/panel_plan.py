from dataclasses import dataclass

import numpy as np
from designs import D
from shape import Surf

BODY = ("Radome", "Cockpit_shell", "Cheek_", "Centre_shell", "Intake_", "Afterbody", "Aft_skin", "FuelTank")
WING = ("Wing", "Trailing_Wing")
FIN = ("FinBase", "FinTop", "Trailing_Fin")
MOVING = ("Canard_", "Elevon", "Rudder", "Door_", "Cover_")
FRAMES = {
    1.40: "Radome flange",
    3.18: "Avionics bay aft edge (inferred)",
    6.48: "Forward body split",
    9.43: "Bay frame aft of gear (inferred)",
    11.86: "Engine and tail split",
    13.26: "Nozzle shroud",
}
SHADES = {
    "skin": (224, "Fixed skin"),
    "edge": (201, "Leading edge strips"),
    "moving": (176, "Controls and gear doors"),
    "heat": (148, "Nozzle heat shields"),
    "metal": (104, "Exhausts, seals and hook"),
    "glass": (78, "Canopy and windscreen"),
}
wing = Surf(D["surfaces"]["wing"])
fin = Surf(D["surfaces"]["fin"])


@dataclass(frozen=True)
class Hatch:
    purpose: str
    parts: tuple
    view: str
    s: float
    offset: float
    length: float
    width: float
    radius: float = 0.045
    port_only: bool = False
    slots: int = 0

    def distance(self, s, offset):
        a = abs(s - self.s) - self.length / 2 + self.radius
        b = abs(offset - self.offset) - self.width / 2 + self.radius
        return np.hypot(a.clip(0), b.clip(0)) + np.minimum(np.maximum(a, b), 0) - self.radius


HATCHES = {
    "A": Hatch("Avionics bay", ("Cockpit_shell",), "side", 2.52, -0.14, 0.62, 0.32),
    "B": Hatch(
        "Upper foothold (left)", ("Cheek_",), "side", 3.76, -0.05, 0.29, 0.14, 0.03, port_only=True
    ),
    "C": Hatch("Canopy hinge access", ("Cockpit_shell",), "top", 5.85, 0, 0.38, 0.32),
    "D": Hatch("Foreplane bearing", ("CanardStub",), "top", 5.5541, 1.135, 0.24, 0.24, 0.12),
    "E": Hatch(
        "Pressure fuel (left)", ("Intake_",), "side", 7.16, -0.34, 0.40, 0.30, 0.07, port_only=True
    ),
    "F": Hatch("Wing inspection", WING, "top", 8.66, 1.93, 0.20, 0.20, 0.10),
    "G": Hatch("Gear hydraulics", ("Intake_",), "side", 8.87, -0.21, 0.40, 0.22),
    "H": Hatch("Engine bay cover", ("Centre_shell",), "bottom", 10.64, 0.605, 2.14, 0.72, 0.105),
    "J": Hatch("Hook actuator", ("Centre_shell",), "bottom", 10.26, 0, 0.45, 0.28),
    "K": Hatch("Rudder drive (left)", FIN, "side", 11.90, 1.32, 0.41, 0.21, port_only=True),
    "L": Hatch("Aft engine cowl", ("Afterbody_",), "bottom", 12.56, 0.565, 1.14, 0.64, 0.09),
    "M": Hatch("Inner elevon drive", WING, "bottom", 10.75, 2.40, 0.43, 0.20),
    "N": Hatch("Outer elevon drive", WING, "bottom", 10.56, 3.23, 0.40, 0.18),
    "P": Hatch("Aft vent", ("Afterbody_",), "side", 12.39, -0.12, 0.30, 0.15, 0.025, slots=4),
    "R": Hatch("Engine inspection", ("Afterbody_",), "top", 12.39, 0.57, 0.36, 0.26),
    "T": Hatch("Outboard inspection", WING, "top", 9.57, 3.11, 0.16, 0.16, 0.08),
    "V": Hatch("Spine service access panel", ("Centre_shell",), "top", 6.97, 0, 0.38, 0.48),
}


def hook_seam(s):
    return np.maximum(np.exp(-((s - 12.11) / 0.024) ** 2), np.exp(-((s - 13.26) / 0.011) ** 2))


def spars(s, span):
    return s - 7.96 - 0.61 * (span - 1.5), s - 9.43 - 0.40 * np.maximum(span - 1.5, 0)


def wing_joints(s, span, leading):
    forward, aft = spars(s, span)
    web = np.where((span >= 1.5) & (span <= 3.97), abs(forward) * 0.85, np.inf)
    edge = np.minimum(abs(span - 1.5), abs(span - 3.97))
    rib = np.minimum(abs(span - 2.8), np.where(leading >= 0, edge, np.inf))
    rear = np.where(span <= 3.97, abs(aft) * 0.93, np.inf)
    frame = np.where(span < 1.5, abs(s - 11.86), np.inf)
    return np.minimum.reduce((abs(leading) * 0.69, web * 1.52, rib * 1.14, rear, frame))


def layout(name, points):
    s, y, z = points.T
    y = abs(y)
    shade = "skin"
    if name.startswith(MOVING):
        shade = "moving"
    elif name.endswith("_glass"):
        shade = "glass"
    elif name == "Hook_fairing":
        shade = "skin"
    elif name.startswith(("Beavertail", "Outlet_panel")):
        shade = "heat"
    elif not name.startswith(BODY + WING + FIN + ("CanardStub",)):
        shade = "metal"
    tone = np.full(len(s), SHADES[shade][0], dtype=np.uint8)
    joint = np.full_like(s, np.inf)
    if name.startswith(BODY):
        for frame in FRAMES:
            joint = np.minimum(joint, abs(s - frame))
        rack = (s >= 1.40) & (s <= 3.18)
        spine = (s >= 6.48) & (s <= 11.86) & (z > 0.5)
        centre = (s <= 13.26) & (((s >= 9.43) & (z < -0.35)) | ((s >= 11.86) & (z > 0.35)))
        joint[rack] = np.minimum(joint[rack], abs(z[rack] + 0.38))
        joint[spine] = np.minimum(joint[spine], abs(y[spine] - 0.40))
        joint[centre] = np.minimum(joint[centre], abs(y[centre] - 0.20))
        tone[s >= 13.26] = SHADES["heat"][0]
    elif name == "Hook_fairing":
        joint = np.minimum(abs(s - 12.11), abs(s - 13.26))
    elif name.startswith(WING + FIN):
        is_wing = name.startswith(WING)
        surface = wing if is_wing else fin
        span, _ = surface.local(y, z)
        leading, trailing, _ = surface.at(span)
        strip_edge = leading + np.minimum((trailing - leading) * 0.12, 0.40 if is_wing else 0.23)
        strip = s < strip_edge
        tone[strip] = SHADES["edge"][0]
        if is_wing:
            joint = wing_joints(s, y, s - strip_edge)
        else:
            joint = np.minimum(abs(s - strip_edge), abs(z - 1.80))
    access = np.full_like(s, np.inf)
    for h in HATCHES.values():
        if not name.startswith(h.parts):
            continue
        if h.view == "side":
            mask = y > (0 if h.parts == FIN else 0.5)
            if h.port_only:
                mask &= points[:, 1] < 0
            offset = z
        else:
            mask = z > 0.15 if h.view == "top" else z < -0.35
            if h.parts == WING:
                mask = (wing.local(y, z)[1] > 0) == (h.view == "top")
            if h.parts == ("CanardStub",):
                mask = z > 0.37 + (y - 0.88) * np.tan(np.radians(4))
            offset = y
        rim = abs(h.distance(s[mask], offset[mask]))
        if h.slots:
            pitch = h.length / (h.slots + 1)
            along = abs(s[mask] - h.s)
            across = abs(offset[mask] - h.offset)
            slits = (along < h.length / 2 - pitch / 2) & (across < h.width * 0.30)
            rim[slits] = np.minimum(
                rim[slits], abs((along[slits] + h.length / 2 + pitch / 2) % pitch - pitch / 2)
            )
        access[mask] = np.minimum(access[mask], rim)
    return tone, joint, access
