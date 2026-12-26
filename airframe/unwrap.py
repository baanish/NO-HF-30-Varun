import json
from pathlib import Path

import numpy as np
import xatlas
from designs import D


def glaze_joint(geometry):
    """Glaze the windscreen joint after packing so the six skin atlases keep their coordinates."""
    c = D["glass"]
    for half in ("Screen", "Canopy"):
        frame, glass = half + "_frame", half + "_glass"
        faces = geometry[frame + "|f"]
        s, _, z = geometry[frame + "|v"][faces].transpose(2, 0, 1)
        offset = s - c["bow"] - c["bow_k"] * (z - c["sill"])
        joint = (abs(offset).max(1) < c["band"] + 1e-6) & (z.min(1) >= c["sill"] + c["rim"] - 1e-6)
        on_glass, triangles = np.unique(faces[joint], return_inverse=True)
        joint_faces = triangles.reshape(-1, 3) + len(geometry[glass + "|v"])
        geometry[glass + "|f"] = np.vstack((geometry[glass + "|f"], joint_faces))
        for field in ("|v", "|n"):
            geometry[glass + field] = np.vstack((geometry[glass + field], geometry[frame + field][on_glass]))
        for rim in (frame, frame + "_inside"):
            keep, index = np.unique(geometry[rim + "|f"][~joint], return_inverse=True)
            geometry[rim + "|f"] = index.reshape(-1, 3)
            geometry[rim + "|uv"] = geometry[rim + "|uv"][~joint]
            for field in ("|v", "|n"):
                geometry[rim + field] = geometry[rim + field][keep]

    panes = ["Screen_glass", "Canopy_glass"]
    glass = np.vstack([geometry[k + "|v"] for k in panes])
    spine = glass[abs(glass[:, 1]) < 1e-5]
    spine = spine[np.argsort(spine[:, 0])]
    start = glass[:, 0].min()
    length = np.ptp(glass[:, 0])
    for k in panes:
        x, y, z = geometry[k + "|v"].T
        chord = np.hypot(y, z - np.interp(x, spine[:, 0], spine[:, 2]))
        angle = np.arctan2(y, z - 0.31)
        arc = np.sign(y) * chord / np.sinc(angle / (2 * np.pi))
        uv = np.column_stack(((x - start) / length, 0.5 + arc / length))
        chart, indices = np.unique(uv.astype("f"), axis=0, return_inverse=True)
        along, across = np.diff(chart, axis=0).T
        collapsed = np.flatnonzero((along == 0) & (across < 1e-6))
        chart[collapsed, 1] -= 0.5e-6
        chart[collapsed + 1, 1] += 0.5e-6
        corners = chart[indices.ravel()[geometry[k + "|f"]]]
        exported = np.round(corners.astype(float), 6)
        assert (np.linalg.det(exported[:, 1:] - exported[:, :1]) > 0).all()
        geometry[k + "|uv"] = corners


base = Path(__file__).parent

d = dict(np.load(base / "airframe.npz"))
spec = json.loads((base / "rig.json").read_text())
atlas = xatlas.Atlas()
for k in spec["parts"]:
    atlas.add_mesh(d[k + "|v"], d[k + "|f"].astype("uint32"))
pack = xatlas.PackOptions()
pack.resolution = 4096
pack.padding = 9
pack.bilinear = True
chart = xatlas.ChartOptions()
chart.max_iterations = 2
chart.fix_winding = True
atlas.generate(chart, pack)
print(atlas.width, atlas.height, atlas.chart_count, atlas.utilization)
for i, k in enumerate(spec["parts"]):
    remap, tri, uv = atlas[i]
    assert np.array_equal(remap[tri], d[k + "|f"]), k
    assert np.isfinite(uv).all() and uv.min() >= 0 and uv.max() <= 1
    if k + "|uv" not in d:
        d[k + "|uv"] = uv[tri]
glaze_joint(d)
np.savez_compressed(base / "mapped.npz", **d)
