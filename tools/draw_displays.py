# /// script
# requires-python = ">=3.10,<3.14"
# dependencies = ["numpy==2.1.2", "scipy==1.14.1", "scikit-image==0.26.0", "trimesh==5.2.6", "networkx==3.3", "rtree==1.4.1", "fast-simplification==0.2.0", "libigl==2.6.3", "embreex==4.4.0.post1", "pillow==11.3.0"]
# ///
"""Draw the damage display, map icon and weapon page front profile from the airframe source.

  uv run tools/draw_displays.py [airframe folder, default airframe/] [--preview sheet.png]

Rerun after a shape change and commit display/, map_icon.png and front_profile.png in unity/Airframe. It runs the folder's own
shape.py and build.py first, so it always draws the current shape. To draw another commit, check it out as a worktree and
pass that worktree's airframe folder.

outline.png is the line drawing that always shows. Every damage section in VarunSections.cs, and the two engines, gets one
solid layer named after it, which the game tints and fades in over the lines. All of them fill the same square, so they go at
the same position and size. The shape is in the colour, white on black, and again in the alpha: the game adds the colour to
the screen. For the same reason the layers meet without overlapping, or two hit sections would glow along their join.
layers.json lists the layers bottom first, with each one's tight box in pixels from the top left.

The display departs from the true view from above in one place: the fin is too thin to see and hides the rudder, so the fin's
three sections share a wider strip, each from where it starts to where the next one does. The map icon is the true outline.
"""
import argparse
import colorsys
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image, ImageChops, ImageDraw, ImageFont
from scipy import ndimage
from trimesh.ray.ray_pyembree import RayMeshIntersector

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "unity" / "Airframe"

SAMPLES = 2048  # the jet is looked up once on a square this wide, a multiple of every image size below
OUTLINE, LAYER, ICON = 1024, 512, 256
FILL = 0.98  # how much of the square the jet's length takes
LINE = 4.5  # width of the line drawing's lines in its own pixels, a little over one on a 1080p screen
FIN_HALF_WIDTH = 0.20  # metres, the width of the Tail section's strip between the engines
SMALLEST = 0.04  # metres: cracks and slivers up to twice this wide go to the area beside them

FIN = ("FinBase", "FinTop", "Rudder")
# The canopy has no damage section of its own in the build.
PART_OF = {"Canopy": "Fuselage_F"}
# Parts the line drawing shows inside their section.
DETAILS = ("Screen_", "Canopy_", "Petals_")
MOVING = ("Door", "Cover", "Gear", "Slider", "Wheel", "Hook")


def build_sections():
    """The build's damage sections and the engines, which VarunEngines.cs adds, with the fin on top."""
    source = (REPO / "unity/Assets/Editor/VarunSections.cs").read_text()
    names = re.findall(r'new Section { Name = "(\w+)"', source)
    for name in re.findall(r'Concat\(Both\("(\w+)"', source):
        names += [name + "_L", name + "_R"]
    engines = (REPO / "unity/Assets/Editor/VarunEngines.cs").read_text()
    assert 'airframe.Place(part.transform, "Engine_" + side)' in engines, "VarunEngines.cs no longer places Engine_L and Engine_R"
    return [name for name in names if name not in FIN] + ["Engine_L", "Engine_R", *FIN]


def disc(radius):
    r = int(np.ceil(radius))
    y, x = np.mgrid[-r : r + 1, -r : r + 1]
    return x * x + y * y <= radius * radius


def tidy(seen, radius):
    solid = ndimage.binary_fill_holes(ndimage.binary_closing(seen >= 0, disc(radius)))
    kept = np.full(seen.shape, -1)
    for index in np.unique(seen[seen >= 0]):
        kept[ndimage.binary_opening(seen == index, disc(radius))] = index
    nearest = ndimage.distance_transform_edt(kept < 0, return_distances=False, return_indices=True)
    return np.where(solid, kept[tuple(nearest)], -1)


def look_down(folder, sections):
    """Two square maps of the jet from above, -1 for none: which section shows, and which area the line drawing outlines."""
    for step in ("shape", "build"):
        subprocess.run([sys.executable, folder / f"{step}.py"], check=True)
    data, parts = np.load(folder / "airframe.npz"), json.loads((folder / "rig.json").read_text())["parts"]
    vertices, faces, areas, count = [], [], [], 0
    names, points = list(sections), {name: [] for name in sections}
    for part, facts in parts.items():
        if (facts["hinge"] or "").startswith(MOVING):
            continue
        section = PART_OF.get(facts["owner"], facts["owner"])
        assert section in points, f"{part} belongs to {section}, which the build has no section for"
        area = next((section + " " + detail for detail in DETAILS if part.startswith(detail)), section)
        if area not in names:
            names.append(area)
        v, f = data[part + "|v"].astype(float), data[part + "|f"]
        points[section].append(v)
        vertices.append(v)
        faces.append(f + count)
        areas.append(np.full(len(f), names.index(area)))
        count += len(v)
    points = {name: np.concatenate(v) for name, v in points.items()}
    mesh = trimesh.Trimesh(np.concatenate(vertices), np.concatenate(faces), process=False)
    start, end = mesh.bounds[:, 0]
    size = (end - start) / (SAMPLES * FILL)
    across = (np.arange(SAMPLES) + 0.5 - SAMPLES / 2) * size
    aft = across + (start + end) / 2
    origin = np.stack([np.repeat(aft, SAMPLES), np.tile(across, SAMPLES), np.full(SAMPLES**2, 10.0)], 1)
    hit = RayMeshIntersector(mesh).intersects_first(origin, np.tile([0.0, 0, -1], (len(origin), 1)))
    area = tidy(np.where(hit >= 0, np.concatenate(areas)[hit], -1).reshape(SAMPLES, SAMPLES), SMALLEST / size)
    outline = area >= 0

    fin = np.concatenate([points[name] for name in FIN])
    thickness = np.array([np.abs(fin[np.abs(fin[:, 0] - s) < 0.1, 1]).max(initial=0) for s in aft])
    strip = ndimage.gaussian_filter1d(np.maximum.accumulate(thickness), 0.1 / size) / thickness.max() * FIN_HALF_WIDTH
    strip[aft > fin[:, 0].max()] = 0
    for name in FIN:
        area[(np.abs(across) < strip[:, None]) & outline & (aft[:, None] >= points[name][:, 0].min())] = names.index(name)
    section_of = np.array([sections.index(name.split()[0]) for name in names] + [-1])
    return section_of[area], area


def shrink(cover, size):
    """Coverage of each pixel of a smaller image, 0 to 255."""
    step = SAMPLES // size
    return Image.fromarray(np.round(cover.reshape(size, step, size, step).mean((1, 3)) * 255).astype(np.uint8))


def draw_lines(area):
    edge = np.zeros(area.shape, bool)
    for axis in (0, 1):
        edge |= (np.diff(area, axis=axis, prepend=-1) != 0) | (np.diff(area, axis=axis, append=-1) != 0)
    return shrink(ndimage.distance_transform_edt(~edge) <= LINE / 2 * SAMPLES / OUTLINE, OUTLINE)


def front_profile(folder):
    """Look aft, with the fixed tip rails but no stores. The weapon page adds the station marks."""
    data = np.load(folder / "airframe.npz")
    rig = json.loads((folder / "rig.json").read_text())
    vertices, faces, labels, count = [], [], [], 0
    groups = {}
    regions = ("Radome", "Cheek_", "Canard", "Wing", "Fin", "Screen_", "Canopy_", "Intake_")
    for name, part in rig["parts"].items():
        if name.startswith(("Pod_", "Gun_", "FuelTank", "Well_", "Pivot_", "Liner_", "Structure_", "Strip_")):
            continue
        if name.startswith(("Pylon_", "Centreline")) and name not in ("Pylon_L3_visible", "Pylon_R3_visible"):
            continue
        if (part["hinge"] or "").startswith(("Gear", "Slider", "Wheel", "Hook")):
            continue
        v, f = data[name + "|v"].astype(float), data[name + "|f"]
        group = next((key for key in regions if name.startswith(key)), "body")
        labels.append(np.full(len(f), groups.setdefault(group, len(groups))))
        vertices.append(v)
        faces.append(f + count)
        count += len(v)

    mesh = trimesh.Trimesh(np.concatenate(vertices), np.concatenate(faces), process=False)
    step = mesh.extents[1] / (SAMPLES * FILL)
    across = (SAMPLES / 2 - np.arange(SAMPLES) - 0.5) * step
    up = across + mesh.bounds[:, 2].mean()
    origin = np.stack([np.full(SAMPLES**2, -1.0), np.tile(across, SAMPLES), np.repeat(up, SAMPLES)], 1)
    hit = RayMeshIntersector(mesh).intersects_first(origin, np.tile([1.0, 0, 0], (len(origin), 1)))
    area = tidy(np.where(hit >= 0, np.concatenate(labels)[hit], -1).reshape(SAMPLES, SAMPLES), 0.012 / step)
    line = draw_lines(area)
    left, top, right, bottom = line.getbbox()
    half = (max(OUTLINE // 2 - left, right - OUTLINE // 2) + 1) // 2 * 2
    extra = (top - bottom) % 4
    bounds = (OUTLINE // 2 - half, top - extra // 2, OUTLINE // 2 + half, bottom + extra - extra // 2)
    scale = OUTLINE / (step * SAMPLES)
    zero = OUTLINE / 2 + mesh.bounds[:, 2].mean() * scale - bounds[1]
    registration = {"pixelsPerMetre": round(scale, 3), "zeroRow": round(zero, 2)}
    (OUT / "front_profile.json").write_text(json.dumps(registration) + "\n", newline="\n")
    print(f"front profile: {scale:.3f} px/m, z=0 at row {zero:.2f}")
    line = line.crop(bounds)
    return Image.merge("RGBA", [line] * 4)


def glow(shapes, height):
    """What the game puts on the screen: every shape scaled on its own, tinted and added."""
    sheet = Image.new("RGB", (height, height))
    for shape, colour in shapes:
        smooth = Image.Resampling.BOX if height < shape.width else Image.Resampling.BICUBIC
        shape = shape.resize((height, height), smooth)
        sheet = ImageChops.add(sheet, Image.merge("RGB", [shape.point(lambda v, c=c: v * c // 255) for c in colour]))
    return sheet


def preview(outline, layers, icon, path):
    sheet = Image.new("RGB", (2160, 1230), (24, 28, 32))
    draw = ImageDraw.Draw(sheet)
    light, yellow, red = (225, 230, 232), (190, 150, 0), (200, 30, 20)

    def text(xy, words, size=22, anchor="la"):
        draw.text(xy, words, light, ImageFont.load_default(size), anchor=anchor)

    text((30, 22), "Line drawing with every layer")
    sheet.paste(glow([(outline, light)] + [(layer, (70, 80, 84)) for layer in layers.values()], 560), (30, 56))
    text((30, 640), "At 1080p size: undamaged, some parts hit, every part hit")
    hurt = {"Nose": red, "Cheek_L": yellow, "WingOuter_L": red, "ElevonInner_R": yellow, "Engine_R": red, "Rudder": yellow}
    for i, hits in enumerate(({}, hurt, dict.fromkeys(layers, red))):
        sheet.paste(glow([(outline, light)] + [(layers[name], colour) for name, colour in hits.items()], 265), (30 + 275 * i, 674))
    text((30, 972), "Map icon")
    x = 30
    for size in (128, 64, 48, 30, 24, 18):
        tile = Image.new("RGB", (size, size), (52, 66, 72))
        tile.paste((255, 255, 255), (0, 0), icon.resize((size, size), Image.Resampling.BOX))
        sheet.paste(tile, (x, 1006))
        text((x + size / 2, 1144), str(size), 16, "ma")
        x += max(size, 24) + 20

    big, left, top = 1120, 950, 56
    text((left, 22), "Layers")
    palette = {
        name: tuple(round(255 * c) for c in colorsys.hsv_to_rgb(i * 0.381966 % 1, 0.62, 0.95 if i % 2 else 0.72))
        for i, name in enumerate(layers)
    }
    sheet.paste(glow([(layer, palette[name]) for name, layer in layers.items()], big), (left, top))
    names = {-1: [], 1: []}
    for name, layer in layers.items():
        rows, columns = np.nonzero(np.asarray(layer) > 127)
        middle = np.argmin((rows - rows.mean()) ** 2 + (columns - columns.mean()) ** 2)
        way = -1 if name.endswith("_L") or name in ("Nose", "Fuselage", *FIN) else 1
        names[way].append((rows[middle] * big / LAYER, columns[middle] * big / LAYER, name))
    for way, column in names.items():
        last = 0
        for y, x, name in sorted(column):
            last = row = max(top + y, last + 32)
            edge = left + big / 2 + way * 390
            draw.line([(edge, row), (left + x, top + y)], light, 1)
            draw.ellipse([left + x - 3, top + y - 3, left + x + 3, top + y + 3], light)
            draw.rectangle([edge + 8 * way - 7, row - 7, edge + 8 * way + 7, row + 7], palette[name])
            text((edge + 22 * way, row), name, 20, "rm" if way < 0 else "lm")
    sheet.save(path)


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("folder", nargs="?", type=Path, default=REPO / "airframe")
    options.add_argument("--preview", type=Path)
    options = options.parse_args()
    sections = build_sections()
    section, area = look_down(options.folder.resolve(), sections)
    outline = draw_lines(area)
    layers = {name: shrink(section == index, LAYER) for index, name in enumerate(sections)}
    icon = shrink(section >= 0, ICON)

    folder = OUT / "display"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.png"):
        old.unlink()
    listing = []
    for name, shape in [("outline", outline), *layers.items()]:
        assert shape.getbbox(), f"{name} does not show from above"
        Image.merge("RGBA", [shape] * 4).save(folder / f"{name}.png", optimize=True)
        if name in layers:
            left, top, right, bottom = shape.getbbox()
            listing.append({"name": name, "x": left, "y": top, "width": right - left, "height": bottom - top})
    (folder / "layers.json").write_text(json.dumps({"size": LAYER, "layers": listing}, indent=1) + "\n", newline="\n")
    solid = Image.new("L", icon.size, 255)
    Image.merge("RGBA", [solid, solid, solid, icon]).save(OUT / "map_icon.png", optimize=True)
    front_profile(options.folder).save(OUT / "front_profile.png", optimize=True)
    if options.preview:
        preview(outline, layers, icon, options.preview)
    print(f"a line drawing of {OUTLINE} pixels, {len(layers)} layers of {LAYER} and a map icon of {ICON}")


if __name__ == "__main__":
    main()
