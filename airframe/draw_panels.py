import argparse
import hashlib
from pathlib import Path

import numpy as np
import trimesh as tm
from clearance import mesh, spec
from panel_plan import BODY, FIN, FRAMES, HATCHES, SHADES, WING, layout
from panels import panel
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import maximum_filter, minimum_filter
from trimesh.ray.ray_pyembree import RayMeshIntersector

INK = "#182a3c"
GREEN = "#006756"
COPPER = "#994012"
MUTED = "#4c5d70"
PAPER = "#ffffff"
MODEL = Path(__file__).resolve().parents[1] / "model" / "HF-30-Varun.blend"


def label(draw, xy, text, size=32, color=INK, bold=False, anchor="lt"):
    font = ImageFont.truetype("segoeuib.ttf" if bold else "segoeui.ttf", size)
    draw.text(xy, text, font=font, fill=color, anchor=anchor)


def badge(draw, xy, key, radius=23):
    x, y = xy
    draw.ellipse(
        (x - radius, y - radius, x + radius, y + radius), fill=GREEN, outline=PAPER, width=2
    )
    label(draw, xy, key, round(radius * 1.2), PAPER, True, "mm")


class Drawing:
    def __init__(self):
        self.parts = [
            k
            for k in spec["parts"]
            if not k.startswith(("Well_", "Pivot_", "Strut_", "Axle_", "Piston_", "Tyre_", "Rim_", "FuelTank"))
        ]
        self.owner = np.repeat(np.arange(len(self.parts)), [len(mesh([k])[1]) for k in self.parts])
        v, f = mesh(self.parts)
        self.model = tm.Trimesh(v, f, process=False)
        self.ray = RayMeshIntersector(self.model)

    def check_hatches(self):
        angles = np.linspace(0, 2 * np.pi, 256, endpoint=False)
        for key, h in HATCHES.items():
            a, b = np.cos(angles) * h.length, np.sin(angles) * h.width
            low, high = np.zeros_like(a), np.ones_like(a)
            for _ in range(16):
                r = (low + high) / 2
                inside = h.distance(h.s + r * a, h.offset + r * b) < 0
                low[inside], high[~inside] = r[inside], r[~inside]
            x = h.s + r * a
            offset = h.offset + r * b
            for side in (-1, 1):
                origin = np.column_stack((x, side * offset, np.full_like(x, 10)))
                if h.view == "side":
                    origin[:, 1], origin[:, 2] = side * 10, offset
                elif h.view == "bottom":
                    origin[:, 2] *= -1
                axis = 1 if h.view == "side" else 2
                direction = np.zeros_like(origin)
                direction[:, axis] = -np.sign(origin[:, axis])
                points, rays, faces = self.ray.intersects_location(
                    origin, direction, multiple_hits=False
                )
                assert len(rays) == len(x), (key, "off the skin")
                indices = self.owner[faces]
                for index in np.unique(indices):
                    name = self.parts[index]
                    _, joint, access = layout(name, points[indices == index])
                    if h.port_only and side == 1:
                        assert access.min() > 0.02, (key, "duplicated on right")
                        continue
                    assert name.startswith(h.parts) and spec["parts"][name]["material"] == "Skin", (
                        key,
                        name,
                    )
                    assert access.max() < 1e-4 and joint.min() > 0.02, (
                        key,
                        name,
                        "hatch crosses a joint or edge",
                    )

    def project(self, view, scale, bounds):
        start, end, low, high = bounds
        width, height = round((end - start) * scale), round((high - low) * scale)
        axis = 1 if view == "side" else 2
        direction = np.eye(3)[axis] * (-1 if view == "top" else 1)
        outline = np.zeros((height, width), np.uint8)
        today = np.full_like(outline, 255)
        proposed = today.copy()
        design = np.zeros_like(outline)
        for row in range(0, height, 96):
            j, i = np.mgrid[row : min(row + 96, height), :width]
            origin = np.zeros((i.size, 3))
            origin[:, 0] = start + (i.ravel() + 0.5) / scale
            origin[:, 3 - axis] = high - (j.ravel() + 0.5) / scale
            origin[:, axis] = -10 * direction[axis]
            hits = self.ray.intersects_first(origin, np.tile(direction, (len(origin), 1)))
            valid = hits >= 0
            faces = hits[valid]
            normals = self.model.face_normals[faces]
            points = origin[valid]
            points[:, axis] += (
                np.einsum("ij,ij->i", self.model.triangles_center[faces] - points, normals)
                / normals[:, axis]
            )
            indices = self.owner[faces]
            for index in np.unique(indices):
                mask = indices == index
                uv = (j.ravel()[valid][mask], i.ravel()[valid][mask])
                k = self.parts[index]
                group = next(
                    (
                        n
                        for n, prefix in enumerate([BODY, WING, FIN, ("CanardStub",)], 1)
                        if k.startswith(prefix)
                    ),
                    index + 5,
                )
                outline[uv] = group
                p = points[mask]
                tone, joint, access = layout(k, p)
                shade = 0.88 + 0.12 * abs(normals[mask, axis])
                skin = spec["parts"][k]["material"] == "Skin"
                current = panel(k, p) if skin else 255
                today[uv] = (224 if skin else tone) * shade * (current / 255)
                dist = np.minimum(joint, access)
                proposed[uv] = tone * shade
                design[uv] = 255 * np.clip(1.45 - (dist - 0.004) * scale, 0, 1)
        boundary = maximum_filter(outline, 2) != minimum_filter(outline, 2)
        views = []
        for image in (today, proposed):
            image[boundary] = np.minimum(image[boundary], 91)
            image[:] = np.minimum(image, minimum_filter(image, 2) * 0.85 + 38)
            views.append(Image.fromarray(image).convert("RGB"))
        design[boundary] = 0
        views[1].paste(COPPER, (0, 0, width, height), Image.fromarray(design))
        return views


def callouts(image, view, scale, bounds, keys):
    start, end, low, high = bounds
    draw = ImageDraw.Draw(image)
    for key in keys:
        h = HATCHES[key]
        for sign in [1, -1] if view != "side" and h.offset else [1]:
            x = round((h.s - start) * scale)
            y = round((high - sign * h.offset) * scale)
            if view == "side":
                by = y + round(0.75 * scale) if key != "K" else y - round(0.60 * scale)
                bx = x
            else:
                bx = x
                by = y - round(sign * (h.width / 2 + 0.37) * scale)
            if not 23 <= by < image.height - 23:
                continue
            draw.line((x, y, bx, by), fill=GREEN, width=3)
            draw.ellipse((x - 4, y - 4, x + 4, y + 4), fill=GREEN)
            badge(draw, (bx, by), key)


def header(draw, width, title, note):
    label(draw, (56, 38), title, 65, INK, True)
    label(draw, (58, 131), note, 32, MUTED)
    revision = hashlib.sha256(MODEL.read_bytes()).hexdigest()[:10]
    label(draw, (width - 56, 58), f"GREY MODEL   /   {revision}", 30, MUTED, True, "rt")
    draw.line((56, 203, width - 56, 203), fill="#b1bdc5", width=3)


def overview(aircraft, folder):
    sheet = Image.new("RGB", (2912, 6100), PAPER)
    draw = ImageDraw.Draw(sheet)
    header(
        draw,
        sheet.width,
        "HF-30 Varun   /   Panel plan",
        "Unpainted. Black: model edges. Copper: panel map. Service locations are inferred. The hook fairing is fixed to the tail.",
    )
    for x, title, color in [
        (56, "Panel mask on grey skin", MUTED),
        (1500, "Joints and access", GREEN),
    ]:
        label(draw, (x, 230), title, 47, color, True)
    y = 312
    for view, caption in [("top", "Above"), ("bottom", "Below"), ("side", "Left side")]:
        side = view == "side"
        scale = 92 if side else 133
        bounds = (-0.18, 14.52, -1.55, 3.42) if side else (-0.18, 14.52, -5.07, 5.07)
        pair = aircraft.project(view, scale, bounds)
        if not side:
            rotation = Image.Transpose.ROTATE_90 if view == "bottom" else Image.Transpose.ROTATE_270
            if view == "bottom":
                pair = [image.transpose(Image.Transpose.FLIP_LEFT_RIGHT) for image in pair]
            pair = [image.transpose(rotation) for image in pair]
        keys = [key for key, h in HATCHES.items() if h.view == view]
        if side:
            callouts(pair[1], view, scale, bounds, keys)
        else:
            for key in keys:
                h = HATCHES[key]
                d = ImageDraw.Draw(pair[1])
                for sign in [1, -1] if h.offset else [1]:
                    x = round((5.07 + sign * h.offset) * scale)
                    yy = round((h.s + 0.18) * scale)
                    bx = x + sign * round((h.width / 2 + (0.75 if key in "FT" else 0.42)) * scale)
                    d.line((x, yy, bx, yy), fill=GREEN, width=3)
                    d.ellipse((x - 4, yy - 4, x + 4, yy + 4), fill=GREEN)
                    badge(d, (bx, yy), key)
        for col, image in enumerate(pair):
            x = 56 + 1444 * col
            label(draw, (x, y), caption, 36, INK, True)
            sheet.paste(image, (x, y + 53))
        y += image.height + 87
    draw.line((56, y, 2856, y), fill="#b1bdc5", width=3)
    label(draw, (56, y + 35), "Access and vents   /   Proposed functions", 43, INK, True)
    label(draw, (1580, y + 35), "Shade key", 43, INK, True)
    for i, (key, h) in enumerate(HATCHES.items()):
        x = 84 + (i // 9) * 706
        cy = y + 135 + (i % 9) * 57
        badge(draw, (x, cy), key)
        label(draw, (x + 44, cy), h.purpose, 32, INK, anchor="lm")
    for i, (value, text) in enumerate(SHADES.values()):
        x = 1580 + 605 * (i // 3)
        cy = y + 135 + (i % 3) * 65
        draw.rectangle((x, cy - 18, x + 66, cy + 18), fill=(value,) * 3, outline=MUTED, width=2)
        label(draw, (x + 88, cy), text, 31, INK, anchor="lm")
    label(draw, (1580, y + 351), "Design choices", 36, COPPER, True)
    for i, text in enumerate(
        [
            "Low left fuel access stays clear of the gear doors.",
            "Two covers per engine leave the hook channel free.",
            "Four drive covers sit ahead of the elevons, between the rails.",
            "The foreplane blades stay clean. Access is on the fixed roots.",
            "Hook fairing joints at 12.11 m and 13.26 m from the nose.",
        ]
    ):
        label(draw, (1580, y + 417 + 48 * i), text, 30)
    y += 668
    draw.line((56, y, 2856, y), fill="#b1bdc5", width=3)
    label(draw, (56, y + 34), "Body joints   /   Metres from the nose", 39, INK, True)
    for i, (station, purpose) in enumerate(FRAMES.items()):
        x = 56 + (i // 3) * 805
        yy = y + 117 + (i % 3) * 57
        label(draw, (x, yy), f"{station:.2f}", 32, GREEN, True)
        label(draw, (x + 120, yy), purpose, 32)
    label(draw, (1730, y + 34), "Skin joints", 39, INK, True)
    for i, text in enumerate(
        [
            "Narrow leading strips, not working slats.",
            "Ribs at 1.50, 2.80 and 3.97 m. Fin joint at Z = 1.80 m.",
            "Spine rails at ±0.40 m. Hook channel at ±0.20 m.",
        ]
    ):
        label(draw, (1730, y + 117 + i * 57), text, 32)
    sheet.crop((0, 0, sheet.width, y + 322)).save(
        folder / "panel-plan.jpg", quality=96, subsampling=0
    )


def detail(aircraft, folder, view, bounds, keys, title, note):
    width = 2520
    scale = (width - 112) / (bounds[1] - bounds[0])
    pair = aircraft.project(view, scale, bounds)
    callouts(pair[1], view, scale, bounds, keys)
    row = pair[0].height + 113
    sheet = Image.new("RGB", (width, 240 + row * 2 + 122), PAPER)
    draw = ImageDraw.Draw(sheet)
    header(draw, width, "HF-30 Varun   /   " + title, note)
    for i, (im, caption) in enumerate(zip(pair, ["Panel mask on grey skin", "Joints and access"])):
        y = 236 + row * i
        label(draw, (56, y), caption, 40, GREEN if i else MUTED, True)
        sheet.paste(im, (56, y + 64))
    y = 240 + 2 * row
    for i, key in enumerate(keys):
        x = 84 + round(i * (width - 112) / len(keys))
        badge(draw, (x, y + 15), key)
        label(draw, (x + 39, y + 15), HATCHES[key].purpose, 32, anchor="lm")
    sheet.save(folder / f"panel-{view}.jpg", quality=96, subsampling=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    folder = parser.parse_args().output
    folder.mkdir(exist_ok=True, parents=True)
    aircraft = Drawing()
    aircraft.check_hatches()
    overview(aircraft, folder)
    detail(
        aircraft,
        folder,
        "top",
        (3.42, 13.52, -1.26, 4.60),
        "CDVFTR",
        "Upper skin",
        "Copper: panel map. Keep the moving blades clear. Put the service panel behind the canopy and small covers on the wing.",
    )
    detail(
        aircraft,
        folder,
        "bottom",
        (6.48, 14.52, -4.48, 4.48),
        "HJLMN",
        "Underside",
        "Copper: panel map. The hook retracts between the engine covers. Each elevon has its own access ahead of the hinge.",
    )
    detail(
        aircraft,
        folder,
        "side",
        (1.12, 13.66, -1.52, 3.22),
        "ABEGKP",
        "Left side",
        "Copper: panel map. The upper foothold, fuel connection and rudder hatch appear on the left only.",
    )
