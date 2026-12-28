import json
from pathlib import Path

import igl
import numpy as np
from scipy.spatial.transform import Rotation

here = Path(__file__).parent

d = dict(np.load(here / "airframe.npz"))
spec = json.loads((here / "rig.json").read_text())


def mesh(names):
    f = []
    v = []
    n = 0
    for k in names:
        f.append(d[k + "|f"].astype("int64") + n)
        v.append(d[k + "|v"].astype(float))
        n += len(v[-1])
    return np.vstack(v), np.vstack(f)


def turn(v, h, t):
    j = spec["rigs"][h]
    p = np.array(j["pivot"])
    return Rotation.from_rotvec(t * np.radians(j["angle"]) * np.array(j["axis"])).apply(v - p) + p


def distance(m):
    v, f = m
    tree = igl.AABB()
    tree.init(v, f)

    def run(q):
        dist, idx, pt = tree.squared_distance(v, f, q)
        i = dist.argmin()
        return np.sqrt(dist[i]), q[i]

    return run


def legs(tag):
    return [k + "_" + tag for k in ["Strut", "Piston", "Axle"]] + [
        k + "_" + t for t in (["NL", "NR"] if tag == "N" else [tag]) for k in ["Tyre", "Rim"]
    ]


def hook_reach():
    hook = turn(mesh(["Hook_visible"])[0], "Hook", 1)
    fairing = mesh(["Hook_fairing"])[0]
    stowed = mesh(["Hook_visible"])[0]
    tyres = [mesh(["Tyre_" + side])[0] for side in "RL"]
    centres = [(v.max(0) + v.min(0)) / 2 for v in tyres]
    assert abs(centres[0][1] - centres[1][1] - 2.49) < 1e-5
    for pitch, compression in [(0, 0), (8, 1), (10, 1), (12, 0)]:
        a = np.radians(pitch)
        up = np.array([-np.sin(a), 0, np.cos(a)])
        for tag, tyre in zip("RL", tyres):
            slider = spec["rigs"]["Slider_" + tag]
            wheel = tyre + compression * slider["stroke_m"] * np.array(slider["axis"])
            ground = (wheel @ up).min()
            reach = ground - (hook @ up).min()
            fairing_gap = (fairing @ up).min() - ground
            stowed_gap = (stowed @ up).min() - ground
            assert min(fairing_gap, stowed_gap) > 0.035
            print(
                tag,
                pitch,
                "deg nose up, compression",
                compression,
                "hook below tyre plane",
                round(reach, 4),
                "m, fairing and stowed gaps",
                round(fairing_gap, 4),
                round(stowed_gap, 4),
                "m",
            )
            assert reach > (1.40 if compression else 0.54)
            if pitch == 0:
                assert abs(reach - 0.85438) < 0.001


def centreline(tag):
    y = spec["sockets"]["Centreline"][1][1]
    for kind in ("Door", "Cover", "Gear"):
        hinge = kind + "_" + tag
        names = legs(tag) if kind == "Gear" else [hinge + "_visible", "Pivot_" + hinge]
        v, _ = mesh(names)
        sign = 1 if tag == "R" else -1
        inner = min((sign * (turn(v, hinge, t)[:, 1] - y)).min() for t in np.linspace(0, 1, 201))
        for store, half_width in [("GPO-500 folded", 0.211), ("20 mm pod", 0.229)]:
            gap = inner - half_width
            print(hinge, store, "lateral envelope gap", round(gap * 1000, 1), "mm")
            assert gap > 0.10


def sweep(tag):
    v, f = mesh(legs(tag))
    covers = ["Cover_" + tag + "_visible", "Pivot_Cover_" + tag]
    door, fd = mesh(["Door_" + tag + "_visible", "Pivot_Door_" + tag] + covers)
    cover, fc = mesh(covers)
    well = mesh(["Well_" + tag])
    hinge = "Gear_" + tag
    op = turn(door, "Door_" + tag, 1)
    check = distance(well)
    gate = distance((op, fd))
    stowed = turn(v, hinge, 1)
    inside = distance((stowed, f))
    down = distance((v, f))
    worst = {}

    def save(label, q, t):
        if label not in worst or q[0] < worst[label][0]:
            worst[label] = q[0], q[1], t

    for t in np.linspace(0, 1, 101):
        q = turn(v, hinge, t)
        save("well", check(q[q[:, 2] > -0.78]), t)
        save("open door", gate(q), t)
        save("closing door", inside(turn(door, "Door_" + tag, t)), t)
        save("cover against deployed leg", down(turn(cover, "Cover_" + tag, t)), t)
    for k, (gap, p, t) in worst.items():
        print(tag, k, round(gap * 1000, 2), "mm at", t, p.round(4))
    return min(gap for gap, p, t in worst.values())


if __name__ == "__main__":
    hook_reach()
    for tag in "RL":
        centreline(tag)
    vals = [sweep(tag) for tag in "NRL"]
    assert min(vals) > 0.009, vals
