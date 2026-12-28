from itertools import combinations

import fast_simplification
import numpy as np
import trimesh as tm
from clearance import here, mesh, spec, turn
from designs import FIN_SEAT
from scipy.optimize import linprog
from scipy.spatial import ConvexHull

data = {}
closed = np.load(here / "closed_panels.npz")
hulls = {}
solid = {}
skins = {}
behind_control = {}
# Metres out from the middle, where the inner wing leaves the intakes and its fixed trailing edge leaves the engines, and how
# far the fin goes on below its seat.
WING_ROOT, TRAILING_ROOT, FIN_FOOT = 1.36, 1.15, 0.10
for owner in sorted(set(p["owner"] for p in spec["parts"].values())):
    names = [
        k
        for k, p in spec["parts"].items()
        if p["owner"] == owner
        and p["material"] in ("Skin", "Glass", "Frame")
        and not k.startswith(("Door", "Cover", "Pylon_", "Centreline_", "FuelTank", "Gun_", "Pod_"))
    ]
    v, f = mesh([k for k in names if not k.startswith("Airbrake_")])
    if owner in ("Fuselage", "Fuselage_F"):
        panels = [closed[k] for k in closed if spec["rigs"][k]["parent"] == owner]
        v = np.vstack([v[f], *panels]).reshape(-1, 3)
        f = np.arange(len(v)).reshape(-1, 3)
    a = tm.Trimesh(v, f, process=True)
    vl, fl, collapses = fast_simplification.simplify(
        a.vertices.copy(), a.faces.astype("i"), target_count=max(96, min(850, len(a.faces) // 5)),
        return_collapses=True,
    )
    if owner.startswith(("Fuselage", "Cheek_", "Intake_", "Tail", "Engine_", "FinBase")):
        height, slope = FIN_SEAT
        x, y, z = a.vertices.T
        seat = abs(z + slope * x - height) < 1e-5
        if owner == "FinBase":
            seat = abs(z + slope * x - height) < 0.15
        seat |= np.minimum(abs(x - 6.48), abs(x - 11.86)) < 1e-5
        seat |= (x > 11.85) & (abs(abs(y) - 0.20) < 1e-5)
        vl, fl, _ = fast_simplification.replay_simplification(
            a.vertices.astype("f"), a.faces.astype("i"), collapses[~seat[collapses].any(1)]
        )
    if owner.startswith("Fin"):
        for k, p in spec["parts"].items():
            if p["owner"] == owner and k.startswith(("Seal_", "EndSeal_")):
                vs, fs = mesh([k])
                if k.startswith("Seal_"):
                    vs, fs = fast_simplification.simplify(vs, fs.astype("i"), target_count=100)
                fl = np.vstack((fl, fs + len(vl)))
                vl = np.vstack((vl, vs))
    data["LOD1_" + owner + "|v"] = vl
    data["LOD1_" + owner + "|f"] = fl
    # What is buried in the body is no target, and the fixed pieces behind a control's hinge line, which no convex shape of
    # their own section can reach round the control, go to the control's hull.
    v, f = mesh([k for k in names if not k.startswith(("Trailing_", "Hook_fairing"))])
    x, y, z = v.T
    keep = np.ones(len(v), bool)
    if owner == "Tail":
        keep = abs(y) <= 0.201
    if owner.startswith("Cheek"):
        stub = mesh(["CanardStub_" + owner[-1]])[0]
        keep = (abs(y) >= 0.85) & (abs(y) <= abs(stub[:, 1]).max())
    if owner.startswith("WingInner"):
        keep = abs(y) >= WING_ROOT
    if owner == "FinBase":
        keep = z + FIN_SEAT[1] * x >= FIN_SEAT[0] - FIN_FOOT
    control = {"FinBase": "Rudder", "FinTop": "Rudder"}.get(owner, owner.replace("Wing", "Elevon"))
    if control != owner:
        j = spec["rigs"][control]
        i = 2 if control == "Rudder" else 1
        behind = x > j["pivot"][0] + (v[:, i] - j["pivot"][i]) * j["axis"][0] / j["axis"][i] - 0.014
        fixed = mesh(["Trailing_" + owner])[0]
        bare = abs(fixed[:, 1]) >= TRAILING_ROOT if i == 1 else fixed[:, 2] + FIN_SEAT[1] * fixed[:, 0] >= FIN_SEAT[0] - FIN_FOOT
        fixed = fixed[bare]
        behind_control.setdefault(control, []).extend((v[keep & behind], fixed))
        keep &= ~behind
    solid[owner] = v[keep]
    f = f[keep[f].all(1)]
    skins[owner] = (v[f].mean(1), np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1))

GAP = 0.020  # metres between neighbouring sections' hulls, or the game's physics pushes the sections apart
i = np.arange(116)
t = i * 2.39996323
h = 1 - (i + 0.5) / 58
r = np.sqrt(1 - h * h)
RAYS = np.vstack([np.column_stack((np.cos(t) * r, np.sin(t) * r, h)), np.eye(3), -np.eye(3)])


def outermost(owner, v):
    rays = (RAYS * [1, -1, 1] if owner.endswith("_L") else RAYS) / np.ptp(v, axis=0)
    return tm.convex.convex_hull(v[np.unique(np.argmax(v @ rays.T, axis=0))])


def cut(hull, normal, limit):
    """The part of a convex hull where v . normal <= limit."""
    v = hull.vertices
    along = v @ normal - limit
    if along.max() <= 0:
        return hull
    a, b = hull.edges_unique.T
    a, b = a[along[a] * along[b] < 0], b[along[a] * along[b] < 0]
    crossing = v[a] + (v[b] - v[a]) * (along[a] / (along[a] - along[b]))[:, None]
    return tm.convex.convex_hull(np.vstack((v[along <= 0], crossing)))


def parting_plane(one, two):
    """The flat cut between two sections that leaves the least of their skin outside their hulls."""
    (p, area_p), (q, area_q) = skins[one], skins[two]
    normals = np.vstack((RAYS, hulls[one].face_normals, -hulls[two].face_normals))
    best = (np.inf, None, None)
    for n in normals:
        a, b = p @ n, q @ n
        low, high = max(a.min(), b.min()) - 0.03, min(a.max(), b.max()) + 0.03
        at = np.linspace(low, high, 160) if high > low else np.array([(low + high) / 2])
        order = np.argsort(a)
        lost = area_p.sum() - np.r_[0, np.cumsum(area_p[order])][np.searchsorted(a[order], at - GAP / 2)]
        order = np.argsort(b)
        lost = lost + np.r_[0, np.cumsum(area_q[order])][np.searchsorted(b[order], at + GAP / 2)]
        least = np.flatnonzero(lost <= lost.min() + 1e-6)
        if lost.min() < best[0] - 1e-6:
            best = (lost.min(), n, at[least[len(least) // 2]])
    return best


def overlaps(a, b, margin=0):
    if np.any(a.bounds[0] > b.bounds[1] + 2 * margin) or np.any(a.bounds[1] < b.bounds[0] - 2 * margin):
        return False
    eq = np.vstack([ConvexHull(m.vertices).equations for m in (a, b)])
    return linprog(np.zeros(3), A_ub=eq[:, :3], b_ub=margin - eq[:, 3], bounds=(None, None)).success


for owner, v in solid.items():
    hulls[owner] = outermost(owner, np.vstack([v, *behind_control.get(owner, [])]))
for one, two in combinations(hulls, 2):
    if one == "Canopy" and two == "Fuselage_F":
        # The game switches the canopy's hull on only once the canopy is thrown off, so until then the cockpit section has
        # to stop the shots at the glass, as the Revoker's does. The canopy keeps the part that sticks out above it.
        middles, areas = skins[one]
        planes = ConvexHull(hulls[two].vertices).equations
        out = [areas[middles @ n[:3] + n[3] > GAP].sum() for n in planes]
        n = planes[np.argmax(out)]
        hulls[one] = cut(hulls[one], -n[:3], n[3] - GAP)
        print(f"canopy hull {hulls[one].volume:.3f} cubic metres, {np.ptp(hulls[one].vertices, axis=0).round(2)}")
    elif overlaps(hulls[one], hulls[two], GAP / 2):
        lost, n, at = parting_plane(one, two)
        hulls[one] = cut(hulls[one], n, at - GAP / 2)
        hulls[two] = cut(hulls[two], -n, -at - GAP / 2)
        print(f"parted {one} and {two}: {lost / 2:.3f} square metres of skin outside")
for owner, hull in hulls.items():
    if len(hull.vertices) > 125:
        hull = hulls[owner] = outermost(owner, hull.vertices)
    assert hull.is_volume and len(hull.vertices) <= 125, owner
    data["Hull_" + owner + "|v"] = hull.vertices
    data["Hull_" + owner + "|f"] = hull.faces
for (one, a), (two, b) in combinations(hulls.items(), 2):
    assert not overlaps(a, b), (one, two)
hook = spec["rigs"]["Hook"]
tilt = np.radians(hook["stowed_up"])
cast = np.array(hook["pivot"]) + [[0, 0, 0], [2.34 * np.cos(tilt), 0, 2.34 * np.sin(tilt)]]
planes = ConvexHull(hulls["Tail"].vertices).equations
for t in np.linspace(0, 1, 137):
    offsets = turn(cast, "Hook", t) @ planes[:, :3].T + planes[:, 3]
    assert offsets.min(0).max() > 0.01, ("hook line inside tail proxy", t)
for name in ("Canard_L", "Canard_R"):
    blade = hulls[name]
    for t in np.linspace(-1, 1, 141):
        pose = tm.Trimesh(turn(blade.vertices, name, t), blade.faces, process=False)
        for other, fixed in hulls.items():
            if other != name:
                assert not overlaps(pose, fixed), (name, other, t)
print("Convex hulls separate at rest and through foreplane travel")
print("LOD tris:", sum(len(v) for k, v in data.items() if k.startswith("LOD") and k.endswith("|f")))
np.savez_compressed(here / "proxies.npz", **data)
