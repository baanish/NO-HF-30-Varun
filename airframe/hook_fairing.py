import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.spatial.transform import Rotation


def fairing(geometry, rig):
    """Fit the housing over the arm inside its existing paint islands."""
    hook = rig["rigs"]["Hook"]
    pivot = [10.86, 0.0, -0.730]
    stowed_up = 3.0
    arm = geometry["Hook_visible|v"]
    stow = Rotation.from_euler("y", -stowed_up, degrees=True)
    arm[:] = stow.apply(arm - hook["pivot"]) + pivot
    geometry["Trunnion|v"] += np.subtract(pivot, hook["pivot"])
    hook.update(pivot=pivot, stowed_up=stowed_up, angle=65.0 + stowed_up)
    stations = [
        (10.520, 0.065, -0.641, -0.639, -0.620, 0.016),
        (10.572, 0.149, -0.667, -0.665, -0.619, 0.037),
        (10.650, 0.182, -0.722, -0.719, -0.617, 0.079),
        (10.695, 0.191, -0.752, -0.735, -0.614, 0.099),
        (10.755, 0.195, -0.779, -0.635, -0.601, 0.109),
        (10.860, 0.197, -0.805, -0.625, -0.595, 0.110),
        (10.965, 0.197, -0.808, -0.632, -0.600, 0.106),
        (11.145, 0.197, -0.796, -0.638, -0.606, 0.071),
        (11.260, 0.197, -0.787, -0.637, -0.599, 0.065),
        (11.455, 0.197, -0.774, -0.628, -0.594, 0.052),
        (11.890, 0.197, -0.754, -0.610, -0.577, 0.051),
        (12.440, 0.197, -0.742, -0.590, -0.551, 0.051),
        (12.790, 0.196, -0.739, -0.567, -0.535, 0.055),
        (12.970, 0.194, -0.738, -0.556, -0.522, 0.091),
        (13.090, 0.193, -0.735, -0.547, -0.515, 0.094),
        (13.190, 0.189, -0.729, -0.543, -0.508, 0.092),
        (13.242, 0.182, -0.716, -0.551, -0.505, 0.081),
        (13.305, 0.172, -0.685, -0.631, -0.497, 0.044),
        (13.385, 0.155, -0.606, -0.599, -0.481, 0.034),
        (13.478, 0.128, -0.514, -0.511, -0.461, 0.025),
        (13.550, 0.068, -0.454, -0.452, -0.436, 0.019),
    ]
    shell = geometry["Hook_fairing|v"]
    rings = shell[:-2].reshape(-1, 18, 3)
    profile = PchipInterpolator(np.arange(len(stations)), stations)
    x, width, lip, roof, top, slot = profile(np.linspace(0, len(stations) - 1, len(rings))).T
    depth = top - lip
    rim = width - slot
    fillet = np.clip((width - 0.135) / 0.055, 0, 1)
    side = [
        (slot - 0.007, roof),
        (slot, roof + 0.07 * (lip - roof)),
        (slot + 0.004, lip + 0.06 * (roof - lip)),
        (slot + 0.008, lip),
        (slot + 0.29 * rim + 0.004, lip + 0.060 * depth),
        (slot + 0.54 * rim, lip + 0.231 * depth),
        (slot + 0.71 * rim, lip + 0.515 * depth),
        (slot + (0.91 - 0.12 * fillet) * rim, lip + 0.815 * depth),
        (width, top),
    ]
    right = np.stack([np.column_stack((x, y, z)) for y, z in side], axis=1)
    rings[:, :9] = right
    rings[:, 9:] = right[:, ::-1] * [1, -1, 1]
    shell[-2:] = [(x[i], 0, top[i] - 0.001) for i in (0, -1)]
