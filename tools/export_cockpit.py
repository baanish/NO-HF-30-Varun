# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "pillow>=10.1"]
# ///
"""Write the cockpit for VarunAirframe.WriteMesh: uv run tools/export_cockpit.py"""

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "airframe"))
from cockpit import PIVOTS, cockpit
from console_maps import FINISH, console_maps


def export(folder):
    parts = cockpit()
    tiles = {name for part in parts.values() for name, _ in part.panels.values()}
    maps, detail = console_maps(tiles)
    size = maps[0].size
    eye_forward = 3.347
    nodes = json.loads((ROOT / "unity/Airframe/varun.json").read_text())["nodes"]
    right, up, forward = next(node["position"] for node in nodes if node["name"] == "Fuselage_F")
    listing, data = [], bytearray()
    for name, part in parts.items():
        pivot = PIVOTS.get(name, (right, forward - eye_forward, up))
        verts, tris = [], []
        for index, (key, face) in enumerate(part.faces):
            normal = np.cross(face[1] - face[0], face[2] - face[0])
            assert np.linalg.norm(normal) > 1e-9, key
            normal /= np.linalg.norm(normal)
            if name == "targetScreen":
                l, b, r, t = key
                uv = np.array([(l, b), (r, b), (r, t), (l, t)]) / (1024, 512)
                w, h = np.linalg.norm(face[1] - face[0]), np.linalg.norm(face[2] - face[1])
                assert abs(w / h - (r - l) / (t - b)) < 0.001
            elif key == "light":
                uv = (0.0, 0.0)
            elif index in part.panels:
                tile, local = part.panels[index]
                if tile in ("sill", "palm", "trim_panel", "adjust"):
                    local = np.column_stack((1 - local[:, 1], local[:, 0]))
                origin, span = detail[tile]
                uv = (origin + span * local) / size
            else:
                assert key in FINISH, key
                origin, span = detail[key]
                planar = np.delete(face, np.argmax(abs(normal)), axis=1)
                extent = np.ptp(planar, axis=0)
                pixels = (planar - planar.min(axis=0) - extent / 2) * np.minimum(3200, span / np.maximum(extent, 1e-6))
                uv = (origin + span / 2 + pixels) / size
            start = len(verts)
            normals = part.normals.get(index, np.broadcast_to(normal, face.shape))
            for point, n, texel in zip(face - pivot, normals, np.broadcast_to(uv, (len(face), 2)), strict=True):
                verts.append((*point[[0, 2, 1]], *n[[0, 2, 1]], *texel))
            tris.extend((start, start + i + 1, start + i) for i in range(1, len(face) - 1))
        vertex_offset = len(data)
        data.extend(np.asarray(verts, dtype="<f4").tobytes())
        submesh = {"material": "cockpit", "indexOffset": len(data), "indexCount": 3 * len(tris)}
        data.extend(np.asarray(tris, dtype="<i4").tobytes())
        listing.append(
            {
                "name": "varun_" + name,
                "node": name,
                "vertexCount": len(verts),
                "vertexOffset": vertex_offset,
                "submeshes": [submesh],
            }
        )
        print(f"{name}: {len(tris)} triangles")
    pivots = {name: {"x": x, "y": z, "z": fwd + eye_forward} for name, (x, fwd, z) in PIVOTS.items()}
    (folder / "cockpit.bin").write_bytes(data)
    (folder / "cockpit.json").write_text(json.dumps(dict(meshes=listing, **pivots), indent=2) + "\n", encoding="utf8")
    for layer, suffix in zip(maps, ["", "_n", "_ao", "_metal"], strict=True):
        layer.save(folder / f"varun_console{suffix}.png")


if __name__ == "__main__":
    export(ROOT / "unity/Airframe")
