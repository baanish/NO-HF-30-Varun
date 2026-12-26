"""Ink the planned seams and cut a narrow V in an otherwise flat normal map."""

import numpy as np
from panel_plan import layout
from panels import size, spec, texels
from PIL import Image
from scipy.ndimage import distance_transform_edt

SEAM_DARKENING = 0.40
SEAM_WIDTH_M = 0.017
GROOVE_DEPTH_TEXELS = 0.20
DARK_PAINT_BOOST = {"blue_reef": 0.13, "pala": 0.19, "navy": 0.08, "flight_test": 0.10, "bdf": 0.10}


def profile(name, points):
    _, joint, hatch = layout(name, points)
    radius = SEAM_WIDTH_M / 2

    def line(distance):
        return np.clip(0.5 + (radius - distance) / 0.0048, 0, 1)

    ink = np.maximum(line(joint), 0.70 * line(hatch * 1.5))
    cut = np.clip(1 - np.minimum(joint, hatch * 1.5) / radius, 0, 1)
    return ink, cut


def darken(key, atlas, ink):
    seam = ink > 0
    rgb = atlas[seam].astype(np.float32)
    shadow = np.clip((80 - rgb.mean(axis=1)) / 45, 0, 1)
    amount = SEAM_DARKENING + DARK_PAINT_BOOST.get(key, 0) * shadow
    atlas[seam] = np.rint(rgb * (1 - amount * ink[seam])[:, None])


def seam_maps(island_edges):
    covered = np.zeros((size, size), bool)
    ink = np.zeros((size, size), np.float32)
    cut = np.zeros_like(ink)
    for name, part in spec["parts"].items():
        if part["material"] != "Skin":
            continue
        for row, col, points in texels(name):
            ink[row, col], cut[row, col] = profile(name, points)
            covered[row, col] = True
        row, col, points = island_edges(name)
        fringe = ~covered[row, col]
        if fringe.any():
            ink[row[fringe], col[fringe]], cut[row[fringe], col[fringe]] = profile(name, points[fringe])
            covered[row, col] = True

    distance, index = distance_transform_edt(~covered, return_indices=True)
    bleed = (distance > 0) & (distance <= 10)
    nearest = index[0][bleed], index[1][bleed]
    ink[bleed], cut[bleed] = ink[nearest], cut[nearest]
    dy, dx = np.gradient(-GROOVE_DEPTH_TEXELS * cut)
    normal = np.full((size, size, 3), [128, 128, 255], np.uint8)
    wall = covered & (cut > 0)
    vectors = np.stack((-dx[wall], dy[wall], np.ones_like(dx[wall])), axis=1)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    normal[wall] = np.rint(127.5 * (1 + vectors))
    normal[bleed] = normal[nearest]

    return ink, Image.fromarray(normal)
