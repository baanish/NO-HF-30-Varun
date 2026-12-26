import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import trimesh as tm
from equipment import loft, rings
from scipy.interpolate import LinearNDInterpolator


def fit_brake(geometry, spec, side):
    name = "Airbrake_" + side
    parts = spec["parts"]
    rig = spec["rigs"][name]
    pivot = np.array(rig["pivot"])
    sign = np.sign(pivot[1])
    along = -sign * np.array(rig["axis"])
    basis = np.array([[1, 0, 0], along, [0, -sign * along[2], sign * along[1]]])
    outer = (geometry[name + "_visible|v"] - pivot) @ basis.T
    skin = LinearNDInterpolator(outer[:, :2], outer[:, 2])
    back = np.linalg.norm([1, 0.45]) * 0.017
    floor = np.linalg.norm([1, 0.45]) * 0.073
    parts["Back_" + name]["material"] = "Exhaust"
    parts["Bay_" + name]["material"] = "Seal"
    panel, bay = defaultdict(list), defaultdict(list)

    def add(key, group, material, hinge=None, eye=None):
        m = tm.util.concatenate(group)
        assert m.is_volume and np.isfinite(m.vertices).all()
        parts[key] = dict(owner=rig["parent"], material=material, hinge=hinge)
        if eye is not None:
            parts[key]["eye"] = (eye @ basis + pivot).tolist()
        geometry[key + "|v"] = (m.vertices @ basis + pivot).astype("f")
        geometry[key + "|f"] = (m.faces if sign == 1 else m.faces[:, ::-1]).astype("i")
        geometry[key + "|uv"] = np.zeros((len(m.faces), 3, 2), "f")

    def strip(group, a, b, width, depth, material="Frame", pitch=0):
        fixed = group is bay
        level, d = (floor, 1) if fixed else (back, -1)
        path = np.subtract(b, a)
        length = np.linalg.norm(path)
        across = np.array([-path[1], path[0]]) * (width / (2 * length))
        rows = []
        for p in np.linspace(a, b, 2 + int(length / 0.09)):
            q = p + np.outer([-1, 1, 1, -1], across)
            h = skin(q) - level + d * np.array([-0.002, -0.002, depth, depth])
            rows.append(np.column_stack([q, h]))
        group[material].append(loft(rows))
        if pitch:
            for p in np.linspace(a, b, 2 + int(length / pitch))[1:-1]:
                h = skin(*p) - level + d * depth
                head = tm.creation.cylinder(radius=0.004, height=0.0035, sections=6)
                group["Alloy" if fixed else "Seal"].append(head.apply_translation([*p, h]))

    def pipe(a, b, r, count=10):
        return tm.creation.cylinder(radius=r, segment=[a, b], sections=count)

    outline = [
        (0.048, -0.205),
        (0.997, -0.205),
        (1.102, -0.086),
        (1.102, 0.112),
        (0.954, 0.266),
        (0.101, 0.266),
        (0.048, 0.201),
    ]
    for a, b in zip(outline, outline[1:] + outline[:1]):
        strip(panel, a, b, 0.022, 0.012, pitch=0.087)
        strip(bay, a, b, 0.016, 0.009, "Exhaust")
    for t in (-0.074, 0.132):
        strip(panel, (0.045, t), (1.08, t), 0.014, 0.014, pitch=0.114)
    for x in (0.227, 0.477, 0.774, 0.938):
        if x == 0.477:
            strip(panel, (x, -0.2), (x, 0.26), 0.032, 0.012, pitch=0.052)
        else:
            for a, b in [(-0.197, -0.063), (0.121, 0.256)]:
                strip(panel, (x, a), (x, b), 0.012, 0.008, "Alloy")
    for x in (0.192, 0.379, 0.655, 0.891):
        for a, b in [(-0.20, -0.026), (0.071, 0.26)]:
            strip(bay, (x, a), (x, b), 0.019, 0.011, "Frame", 0.043)
    for t in (-0.113, 0.162):
        for a, b, group in [(-0.061, -0.029, bay), (-0.027, 0.027, panel), (0.029, 0.061, bay)]:
            x, h = (0.019, -0.061)
            group["Alloy"].append(pipe([x, t + a, h], [x, t + b, h], 0.009, 12))
            level = -0.033 if group is panel else -0.104
            block = tm.creation.box([0.013, b - a, abs(level - h)])
            group["Frame"].append(block.apply_translation([x, t + (a + b) / 2, (level + h) / 2]))
    for t in (-0.029, 0.074):
        strip(bay, (0.041, t), (1.084, t), 0.011, 0.011, "Exhaust")
    for i, t in enumerate([0.096, 0.116]):
        port = 0.922 - i * 0.068
        route = [
            (0.078, 0.048),
            (0.078, t - 0.017),
            (0.095, t),
            (port - 0.045, t),
            (port, t + 0.054),
            (port, 0.224),
        ]
        path = [[x, w, skin(x, w) - floor + 0.018] for x, w in route]
        for a, b in zip(path, path[1:]):
            bay["Alloy" if i else "Chrome"].append(pipe(a, b, 0.004))
        x, w, h = path[-1]
        bay["Exhaust"].append(pipe([x, w, h - 0.027], [x, w, h - 0.007], 0.018, 12))
        bay["Alloy"].append(pipe([x, w, h - 0.009], [x, w, h + 0.007], 0.013, 6))
        bay["Exhaust"].append(pipe([x, w - 0.025, h], [x, w, h], 0.008))
        bay["Chrome"].append(pipe([x, w - 0.021, h], [x, w - 0.012, h], 0.010, 6))
        for x in [0.189, 0.38, 0.655]:
            h = skin(x, t) - floor + 0.017
            bay["Exhaust"].append(pipe([x - 0.008, t, h], [x + 0.008, t, h], 0.007))

    anchor = np.array([0.078, 0.023, -0.069])
    joint = np.array([0.477, 0.023, -0.057])
    for group, eye, end in [(bay, anchor, -0.095), (panel, joint, -0.031)]:
        x, t, h = eye
        for offset in [-0.017, 0.017]:
            block = tm.creation.box([0.028, 0.007, abs(end - h)])
            group["Frame"].append(block.apply_translation([x, t + offset, (end + h) / 2]))
            group["Frame"].append(pipe([x, t + offset - 0.0035, h], [x, t + offset + 0.0035, h], 0.014))
        group["Alloy"].append(pipe([x, t - 0.024, h], [x, t + 0.024, h], 0.006))
    for group, title, hinge in [(panel, "Ribs", name), (bay, "Well", None)]:
        for material, pieces in group.items():
            add(f"Airbrake_{title}_{material}_{side}", pieces, material, hinge)

    axis = (joint - anchor) / np.linalg.norm(joint - anchor)
    barrel = rings(
        [
            (0.019, 0.011),
            (0.031, 0.019),
            (0.056, 0.019),
            (0.059, 0.017),
            (0.303, 0.017),
            (0.306, 0.019),
            (0.324, 0.019),
            (0.331, 0.015),
            (0.331, 0.0105),
            (0.019, 0.0105),
        ],
        0,
        0,
        16,
        True,
    )
    barrel.vertices = barrel.vertices @ np.array([axis, [0, 1, 0], [-axis[2], 0, axis[0]]]) + anchor
    for title, start, vec, material, hinge in [
        ("Cylinder", anchor, axis, "Alloy", None),
        ("Rod", joint, -axis, "Chrome", name),
    ]:
        eye = pipe(start - [0, 0.011, 0], start + [0, 0.011, 0], 0.012, 16)
        neck = pipe(start + 0.008 * vec, start + 0.031 * vec, 0.011, 12)
        shaft = barrel if hinge is None else pipe(start + 0.026 * vec, start + 0.231 * vec, 0.009, 16)
        add(f"Airbrake_{title}_{side}", [eye, neck, shaft], material, hinge, start)


if __name__ == "__main__":
    base = Path(__file__).parent
    geometry = dict(np.load(base / "mapped.npz"))
    spec = json.loads((base / "rig.json").read_text())
    for side in "RL":
        fit_brake(geometry, spec, side)
    np.savez_compressed(base / "mapped.npz", **geometry)
    np.savez(base / "airframe.npz", **{k: v for k, v in geometry.items() if not k.endswith("|uv")})
    (base / "rig.json").write_text(json.dumps(spec, indent=2))
