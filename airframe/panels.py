import json
from pathlib import Path

import numpy as np
from PIL import Image
from panel_plan import hook_seam, layout
from scipy.ndimage import maximum_filter, minimum_filter

base = Path(__file__).parent
mesh = np.load(base / "mapped.npz")
spec = json.loads((base / "rig.json").read_text())
size = 4096


def panel(k, p):
    if k == "Hook_fairing":
        return np.rint(255 - 86 * hook_seam(p[:, 0])).astype(np.uint8)
    _, joint, access = layout(k, p)
    skin = 255 - 124 * np.clip((0.0084 - joint) / 0.0048, 0, 1)
    covers = 255 - 86 * np.clip((0.0064 - access) / 0.0048, 0, 1)
    return np.minimum(skin, covers).astype(np.uint8)


def texels(k, size=size):
    uv = mesh[k + "|uv"] * [size, -size] + [0, size]
    xyz = mesh[k + "|v"][mesh[k + "|f"]]
    low = np.maximum(np.floor(uv.min(1)).astype(int), 0)
    dim = np.minimum(np.ceil(uv.max(1)).astype(int), size) - low
    counts = dim.prod(1)
    ends = counts.cumsum()
    i = 0
    while i < len(uv):
        j = min(len(uv), max(i + 1, np.searchsorted(ends, ends[i] + 140000)))
        a, b, c = uv[i:j].transpose(1, 0, 2)
        u = b - a
        v = c - a
        n = np.repeat(np.arange(j - i), counts[i:j])
        idx = np.arange(len(n)) - (ends[i:j] - counts[i:j])[n] + ends[i] - counts[i]
        xx = low[i:j, 0][n] + idx % dim[i:j, 0][n]
        yy = low[i:j, 1][n] + idx // dim[i:j, 0][n]
        q = np.column_stack((xx, yy)) + 0.5 - a[n]
        area = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
        area[np.abs(area) < 1e-10] = np.nan
        s = (q[:, 0] * v[n, 1] - q[:, 1] * v[n, 0]) / area[n]
        t = (q[:, 1] * u[n, 0] - q[:, 0] * u[n, 1]) / area[n]
        good = (s >= 0) & (t >= 0) & (s + t <= 1)
        tx = xx[good]
        ty = yy[good]
        w = np.column_stack((1 - s - t, s, t))[good]
        p = np.einsum("ij,ijk->ik", w, xyz[i:j][n[good]])
        yield ty, tx, p
        i = j


if __name__ == "__main__":
    atlas = np.full((size, size), 255, np.uint8)
    covered = np.zeros_like(atlas, bool)
    for k, p in spec["parts"].items():
        if p["material"] == "Skin":
            for ty, tx, points in texels(k):
                atlas[ty, tx] = panel(k, points)
                covered[ty, tx] = True
    for _ in range(6):
        edge = maximum_filter(covered, 3) & ~covered
        atlas[edge] = minimum_filter(atlas, 3)[edge]
        covered |= edge
    print("atlas", atlas.shape, "coverage", round(covered.mean(), 3), "seams", np.sum(atlas < 220))
    Image.fromarray(atlas).save(base / "Varun-panels.png")
