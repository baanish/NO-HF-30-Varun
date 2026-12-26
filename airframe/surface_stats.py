"""Measure source maps or a photographed seam without exporting samples."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates


def distribution(name, data):
    sample = data.ravel()
    print(
        name,
        "mean sd",
        round(float(sample.mean()), 3),
        round(float(sample.std()), 3),
        "p10/50/90/95/99",
        np.round(np.percentile(sample, (10, 50, 90, 95, 99)), 3),
    )


def maps(normal, metal, colour):
    for path in (normal, metal, colour):
        image = Image.open(path)
        data = np.asarray(image.convert("RGBA"))[::2, ::2]
        print(path.name, image.size, image.mode, "channel means", data.mean((0, 1)).round(2))
        if path == normal:
            x, y = data[..., 0], data[..., 1]
            if x.mean() > 249:
                x = data[..., 3]
            slope = np.hypot(x / 127.5 - 1, y / 127.5 - 1)
            distribution("tilt degrees", np.degrees(np.arcsin(slope.clip(0, 1))))
        elif path == metal:
            distribution("metal", data[..., 0] / 255)
            distribution("smoothness", data[..., 3] / 255)
        else:
            distribution("sRGB luma", data[..., :3] @ [0.2126, 0.7152, 0.0722])


def seam(image, line):
    luma = np.asarray(Image.open(image).convert("RGB")) @ [0.2126, 0.7152, 0.0722]
    a, b = np.array(line).reshape(2, 2)
    x, y = b - a
    length = np.hypot(x, y)
    centres = np.linspace(a, b, round(length))
    cross = np.arange(-10, 10.25, 0.25)
    coords = centres[:, None] + np.outer(cross, [-y, x]) / length
    rows = map_coordinates(luma, coords.T[::-1], order=1).T
    paint = rows[:, abs(cross) >= 6]
    baseline = np.median(paint, axis=1)
    dip = baseline[:, None] - rows
    core = abs(cross) <= 3
    depth = dip[:, core].max(axis=1)
    width = (dip[:, core] >= 0.5 * depth[:, None]).sum(axis=1) * 0.25
    print(
        image.name,
        line,
        "sRGB flank mean and sd",
        paint.mean().round(2),
        paint.std().round(2),
        "median dip %",
        np.median(100 * depth / baseline).round(2),
        "median half-depth width px",
        np.median(width),
    )


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    commands = args.add_subparsers(required=True)
    atlas = commands.add_parser("maps")
    atlas.set_defaults(run=maps)
    for name in ("normal", "metal", "colour"):
        atlas.add_argument(name, type=Path)
    photo = commands.add_parser("seam")
    photo.set_defaults(run=seam)
    photo.add_argument("image", type=Path)
    photo.add_argument("line", type=float, nargs=4, help="Seam endpoints in pixels: x1 y1 x2 y2")
    options = vars(args.parse_args())
    options.pop("run")(**options)
