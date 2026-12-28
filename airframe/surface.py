"""Bake paint and material response on the same samples of the skin."""

import numpy as np
from finish import Detail
from panel_plan import layout
from panels import size
from PIL import Image


def tail_weight(name, points):
    if name in ("Beavertail", "Outlet_panel"):
        return np.ones(len(points))
    if not name.startswith("Aft_skin"):
        return np.zeros(len(points))
    s, y, _ = points.T
    t = np.clip(np.minimum((s - 13.615) / 0.088, (0.324 - abs(y)) / 0.052), 0, 1)
    return t * t * (3 - 2 * t)


def byte(a):
    return np.rint(np.clip(a, 0, 255)).astype(np.uint8)


class Surface:
    def __init__(self):
        self.height = np.zeros((size, size), np.float32)
        self.metal = np.full((size, size), 13, np.uint8)
        self.gloss = np.full((size, size), 107, np.uint8)

    def sample(self, name, row, col, points):
        _, joint, hatch = layout(name, points)
        detail = Detail(len(points))
        detail.draw(name, points, joint, hatch)
        tail = tail_weight(name, points)
        self.metal[row, col] = byte(255 * detail.metal * (1 - tail) + 148 * tail)
        self.gloss[row, col] = byte(255 * detail.gloss * (1 - tail) + 41 * tail)
        self.height[row, col] = detail.height * (1 - tail)
        return detail

    def save(self, destination, bleed, nearest):
        self.height[bleed] = self.height[nearest]
        dy, dx = np.gradient(self.height)
        scale = 127.5 / np.sqrt(1 + dx * dx + dy * dy)
        normal = np.stack((byte(127.5 - dx * scale), byte(127.5 + dy * scale), byte(127.5 + scale)), axis=-1)
        normal[bleed] = normal[nearest]
        Image.fromarray(normal).save(destination / "varun_skin_n.png")

        def channel(field):
            field[bleed] = field[nearest]
            return Image.fromarray(field).resize((1024, 1024), Image.Resampling.BOX)

        metal = channel(self.metal)
        Image.merge("RGBA", (metal, metal, metal, channel(self.gloss))).save(destination / "varun_skin_metal.png")
