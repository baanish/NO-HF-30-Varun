import numpy as np
import trimesh as tm
from clearance import legs, mesh, spec, turn
from trimesh.ray.ray_pyembree import RayMeshIntersector


def edges(v, f):
    idx = np.unique(np.sort(np.vstack((f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]])), 1), axis=0)
    return v[idx]


def crossings(m):
    v, f = m
    ray = RayMeshIntersector(tm.Trimesh(v, f, process=False))
    lo, hi = v.min(0), v.max(0)

    def test(e):
        e = e[((e.max(1) >= lo) & (e.min(1) <= hi)).all(1)]
        if not len(e):
            return np.empty((0, 3))
        a, b = e[:, 0], e[:, 1]
        p, i, _ = ray.intersects_location(a, b - a, multiple_hits=False)
        return p[np.linalg.norm(p - a[i], axis=1) < np.linalg.norm(b[i] - a[i], axis=1) - 1e-5]

    return test


def motion(label, moving, stationary, poses, hinge):
    v, f = mesh(moving)
    a, b = mesh(stationary)
    va, ab = edges(v, f), edges(a, b)
    hitA, hitB = crossings((v, f)), crossings((a, b))
    hits = []
    for t in poses:
        inv = turn(ab.reshape(-1, 3), hinge, -t).reshape(ab.shape)
        inv = inv[((inv.max(1) >= v.min(0)) & (inv.min(1) <= v.max(0))).all(1)]
        q = hitA(inv)
        p = hitB(turn(va.reshape(-1, 3), hinge, t).reshape(va.shape))
        h = np.vstack([turn(q, hinge, t) if len(q) else q, p])
        if len(h):
            hits.append((round(float(t), 3), len(h), h.min(0).round(4), h.max(0).round(4)))
    print(
        label,
        len(hits),
        "colliding samples",
        (hits[0], max(hits, key=lambda i: i[1]), hits[-1]) if hits else "",
        flush=True,
    )
    assert not hits, label


def compression(tag):
    slide = spec["rigs"]["Slider_" + tag]
    offset = np.array(slide["axis"]) * slide["stroke_m"]
    v, f = mesh(legs(tag)[3:])
    a, b = mesh(["Strut_" + tag, "Well_" + tag, "Cover_" + tag + "_visible"])
    door, faces = mesh(["Door_" + tag + "_visible"])
    b = np.vstack((b, faces + len(a)))
    a = np.vstack((a, turn(door, "Door_" + tag, 1)))
    fixed = crossings((a, b))
    rolling = crossings((v, f))
    tyre, body = edges(v, f), edges(a, b)
    for t in np.linspace(0, 1, 33):
        assert not len(fixed(tyre + t * offset)), (tag, t)
        assert not len(rolling(body - t * offset)), (tag, t)
    print(tag, slide["stroke_m"], "m suspension stroke clear")


if __name__ == "__main__":
    afterbody = ["Afterbody", "Afterbody_L", "Afterbody_R"]
    shroud = [
        "Aft_skin",
        "Aft_skin_L",
        "Aft_skin_R",
        "Beavertail",
        "Hook_fairing",
        "Outlet_seam",
        "Outlet_panel",
        "Collar_R",
        "Collar_L",
    ]
    v, f = mesh(["Petals_L", "Petals_R"])
    a, b = mesh(shroud)
    assert not len(crossings((a, b))(edges(v, f)))
    assert not len(crossings((v, f))(edges(a, b)))
    for tag in "NRL":
        compression(tag)
        body = ["Well_" + tag, "Cockpit_shell" if tag == "N" else "Centre_shell"]
        motion(tag + " fold", legs(tag), body, np.linspace(0, 1, 31), "Gear_" + tag)
        motion(
            tag + " door",
            [
                "Door_" + tag + "_visible",
                "Cover_" + tag + "_visible",
                "Pivot_Door_" + tag,
                "Pivot_Cover_" + tag,
            ],
            body,
            np.linspace(0.02, 1, 31),
            "Door_" + tag,
        )
        motion(
            tag + " cover",
            ["Cover_" + tag + "_visible", "Pivot_Cover_" + tag],
            legs(tag),
            np.linspace(0, 1, 31),
            "Cover_" + tag,
        )
        if tag != "N":
            motion(
                "Canard_" + tag,
                ["Canard_" + tag + "_visible"],
                [
                    "Screen_frame",
                    "Screen_glass",
                    "Canopy_frame",
                    "Canopy_glass",
                    "Cockpit_shell",
                    "Centre_shell",
                    "Cheek_" + tag,
                    "CanardStub_" + tag,
                    "Intake_" + tag,
                    "WingInner_" + tag,
                ],
                np.linspace(-1, 1, 281),
                "Canard_" + tag,
            )
    motion(
        "canopy",
        ["Canopy_frame", "Canopy_glass"],
        [
            "Screen_frame",
            "Screen_glass",
            "Cockpit_shell",
            "Canard_R_visible",
            "Canard_L_visible",
            "CanardStub_R",
            "CanardStub_L",
        ],
        np.linspace(0.01, 1, 24),
        "Canopy",
    )
    motion(
        "hook",
        ["Hook_visible"],
        afterbody
        + shroud
        + ["Petals_L", "Petals_R", "Throat_L", "Throat_R", "Centre_shell", "Trunnion"],
        np.linspace(0, 1, 521),
        "Hook",
    )
    for tag in "RL":
        for section in ["Inner", "Outer"]:
            k = "Elevon" + section + "_" + tag
            wing = "Wing" + section + "_" + tag
            motion(
                k,
                [k + "_visible"],
                [wing, "Trailing_" + wing, "Centre_shell", "Intake_" + tag] + afterbody,
                np.linspace(-1, 1, 25),
                k,
            )
    motion(
        "Rudder",
        ["Rudder_visible"],
        ["FinBase", "FinTop", "Trailing_FinBase", "Trailing_FinTop"] + afterbody,
        np.linspace(-1, 1, 25),
        "Rudder",
    )
