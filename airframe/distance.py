import json
from pathlib import Path

import igl
import numpy as np

base = Path(__file__).parent
parts = json.loads((base / "rig.json").read_text())["parts"]
mesh = dict(np.load(base / "mapped.npz"))
proxies = np.load(base / "proxies.npz")


def closest(points, triangles):
    faces = np.arange(3 * len(triangles), dtype=np.int64).reshape(-1, 3)
    return igl.point_mesh_squared_distance(points, triangles.reshape(-1, triangles.shape[-1]), faces)


def signed_area(uv):
    exported = np.round(uv.astype("f").astype(float), 6)
    return np.linalg.det(exported[:, 1:] - exported[:, :1])


def project(corners, triangles, uv):
    """Keep all three corners on the same paint island, even where simplification crossed a seam."""
    usable = abs(signed_area(uv)) > 1e-12
    triangles, uv = triangles[usable], uv[usable]
    _, vertices = np.unique(uv.reshape(-1, 2), axis=0, return_inverse=True)
    _, charts = igl.facet_components(vertices.reshape(-1, 3).astype(np.int64))
    _, centre, point = closest(corners.mean(1), triangles)
    weights = igl.barycentric_coordinates(point, *triangles[centre].transpose(1, 0, 2))
    middle = np.einsum("ij,ijk->ik", weights, uv[centre])
    result = np.empty((len(corners), 3, 2))
    for chart in np.unique(charts[centre]):
        faces = charts[centre] == chart
        source = charts == chart
        _, index, nearest = closest(corners[faces].reshape(-1, 3), triangles[source])
        weights = igl.barycentric_coordinates(nearest, *triangles[source][index].transpose(1, 0, 2))
        island = uv[source]
        mapped = np.einsum("ij,ijk->ik", weights, island[index]).reshape(-1, 3, 2)
        anchor = uv[centre[faces]]
        folded = signed_area(mapped) * np.sign(signed_area(anchor)) <= 1e-12
        mapped[folded] = anchor[folded]
        origin = middle[faces, None]
        pending = np.arange(len(mapped))
        for _ in range(3):
            current = mapped[pending]
            edge = np.roll(current, 1, axis=1) - current
            samples = np.vstack([current + t * edge for t in np.arange(8) / 8])
            distance, _, _ = closest(samples.reshape(-1, 2), island)
            pending = pending[distance.reshape(8, -1, 3).max((0, 2)) > (3 / 4096) ** 2]
            if not pending.size:
                break
            mapped[pending] = (origin[pending] + mapped[pending]) / 2
        mapped[pending] = anchor[pending]
        result[faces] = mapped
    assert (abs(signed_area(result)) > 1e-12).all()
    return result


for key in sorted(k[:-2] for k in proxies if k.startswith("LOD1_") and k.endswith("|v")):
    owner = key[5:]
    names = [
        k
        for k, part in parts.items()
        if part["owner"] == owner
        and (part["material"] in ("Skin", "Frame", "Glass") or k.startswith(("Seal_", "EndSeal_")))
        and not k.startswith(("Pylon_", "Centreline_", "FuelTank", "Gun_", "Pod_", "Structure_", "Airbrake_Ribs_", "Airbrake_Well_"))
    ]
    corners = proxies[key + "|v"][proxies[key + "|f"]].astype(float)
    triangles = [mesh[k + "|v"][mesh[k + "|f"]].astype(float) for k in names]
    _, index, _ = closest(corners.mean(1), np.concatenate(triangles))
    source = np.repeat(names, [len(t) for t in triangles])[index]
    result = np.zeros((len(corners), 3, 2))
    for name, original in zip(names, triangles):
        faces = source == name
        if parts[name]["material"] == "Skin" and faces.any():
            result[faces] = project(corners[faces], original, mesh[name + "|uv"].astype(float))
    assert np.isfinite(result).all() and result.min() >= 0 and result.max() <= 1
    mesh[key + "|uv"] = result.astype("f")

np.savez_compressed(base / "mapped.npz", **mesh)
