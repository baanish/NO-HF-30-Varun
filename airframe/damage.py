from pathlib import Path

import igl
import numpy as np
from panel_plan import layout
from panels import mesh, spec, texels
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree

SIZE = 2048
OUTPUT = Path(__file__).parent.parent / "unity" / "Airframe"


def skin():
    position = np.zeros((SIZE, SIZE, 3), np.float32)
    used = np.zeros((SIZE, SIZE), bool)
    protected = np.zeros_like(used)
    equipment = np.zeros_like(used)
    for name, part in spec["parts"].items():
        if part["material"] != "Skin" or name in ("Pod_R_Skin", "FuelTank"):
            continue
        for row, col, p in texels(name, SIZE):
            position[row, col] = p
            used[row, col] = True
            if name in ("Pod_L_Skin", "Gun_R_Skin"):
                equipment[row, col] = True
                protected[row, col] = (name == "Gun_R_Skin") | (p[:, 0] < 4.65) | (p[:, 0] > 6.65)
                continue
            _, seam, hatch = layout(name, p)
            closed = (seam < 0.026) | (hatch < 0.022)
            if name.startswith(("Pylon_", "Centreline_", "Door_", "Cover_", "Airbrake_", "Hook_", "Outlet_")):
                closed[:] = True
            protected[row[closed], col[closed]] = True
    return position, used, protected, equipment


def fractures(p, airframe):
    rng = np.random.default_rng(30)
    pitch = 0.41
    axes = [np.arange(a - pitch, b + pitch, pitch) for a, b in zip(airframe.min(0), airframe.max(0))]
    sites = np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)
    sites += rng.uniform(-0.48, 0.48, sites.shape) * pitch
    warped = p + 0.044 * np.sin(p[:, [2, 0, 1]] * [13, 8, 11]) + 0.012 * np.sin(p[:, [1, 2, 0]] * 53)
    distance, index = cKDTree(sites).query(warped, k=2)
    rim = distance[:, 0] / distance[:, 1]
    rank = rng.random(len(sites))[index[:, 0]]
    noise = rng.standard_normal((128, 128, 128), dtype=np.float32)
    grain = map_coordinates(noise, p.T / 0.023, order=1, mode="grid-wrap")
    grain += 0.67 * map_coordinates(noise, p.T / 0.071, order=1, mode="grid-wrap")
    score = rank + 0.36 * rim**2 + 0.046 * grain
    smoke = map_coordinates(noise, p.T / 0.32, order=1, mode="grid-wrap")
    return score, grain, smoke


def normals(height, used):
    dy, dx = np.gradient(gaussian_filter(height, 0.8))
    n = np.stack((-dx, dy, np.ones_like(height)), axis=-1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    n[~used] = (0, 0, 1)
    return np.rint(127.5 * (1 + n)).astype(np.uint8)


def scorch():
    rng = np.random.default_rng(305)
    size = 512, 1024
    def grain(sigma):
        noise = gaussian_filter(rng.standard_normal(size), sigma, mode="wrap")
        return noise / noise.std()

    scale = grain(16) + 0.5 * grain(6) + 0.26 * grain(1.6)
    ash = np.clip(0.24 * scale + 0.25, 0, 1)
    edge = np.exp(-((scale - 0.88) / 0.24) ** 2)
    streak = np.clip(grain((18, 1)) + grain(3) - 1.85, 0, 1)
    metal = 19 + 36 * ash + 6 * grain(0.6) + 13 * edge + 14 * streak
    rgb = metal[:, :, None] * [0.94, 1, 1.06] + ash[:, :, None] ** 3 * [23, 7, -5]
    Image.fromarray(np.rint(rgb.clip(5, 105)).astype(np.uint8)).save(OUTPUT / "varun_scorch.png")


def bake():
    position, used, protected, equipment = skin()
    score, grain, smoke = fractures(position[used], position[used & ~equipment])
    fractions = np.array([0, 0.016, 0.032, 0.056, 0.074, 0.090, 0.135])
    airframe = used & ~protected & ~equipment
    thresholds = np.quantile(score[airframe[used]], fractions * used.size / airframe.sum())
    alpha = np.interp(score, thresholds, [4, 77, 107, 120, 125, 127.5, 206])
    alpha[protected[used]] = 255
    torn = np.clip((thresholds[-2] - score) * 8 + 0.5, 0, 1)
    soot = np.clip(0.84 - 0.6 * score + 0.29 * smoke + 0.077 * grain + 0.17 * torn, 0, 1)
    edge = np.exp(-((score - thresholds[-2]) / 0.035) ** 2)
    colour = 245 - soot[:, None] * [167, 178, 187] + edge[:, None] * [74, 79, 83]

    height = np.zeros_like(used, dtype=np.float32)
    height[used] = -1.35 * torn + 0.87 * edge + 0.22 * soot * grain
    rgba = np.full((SIZE, SIZE, 4), 255, np.uint8)
    rgba[used] = np.rint(np.column_stack((colour, alpha)).clip(0, 255))
    lining = mesh["Liner_Fuselage_F|v"].astype(float), mesh["Liner_Fuselage_F|f"].astype("int64")
    for row, col, p in texels("Cockpit_shell", SIZE):
        distance, _, _ = igl.point_mesh_squared_distance(p, *lining)
        side = (abs(p[:, 1]) > 0.49) & (p[:, 2] > -0.39) & (p[:, 2] < 0.24)
        guard = (distance > 0.024**2) | side
        rgba[row[guard], col[guard], 3] = 255
    for name in ("Intake_L", "Intake_R"):
        for row, col, p in texels(name, SIZE):
            fade = np.clip((p[:, 2] - 0.08) / 0.12, 0, 1)
            rgba[row, col] = np.rint(rgba[row, col] * (1 - fade[:, None]) + 255 * fade[:, None])
            height[row, col] *= 1 - fade
    assert np.all(rgba[protected | ~used, 3] == 255)
    Image.fromarray(rgba).save(OUTPUT / "varun_damage.png")
    Image.fromarray(normals(height, used)).save(OUTPUT / "varun_damage_n.png")
    for hp in [100, 95, 90, 80, 60, 40, 20, 0]:
        holes = (1 - hp / 100) * (rgba[:, :, 3] / 255 - 0.52) + 0.02 < 0
        print(hp, "HP:", round(100 * holes.mean(), 2), "% of atlas open")


if __name__ == "__main__":
    bake()
    scorch()
