"""How much of the drawn jet a shot can cross without touching a collision hull, seen from seven directions.

  python airframe/hull_coverage.py [folder holding airframe.npz, rig.json and proxies.npz; default airframe/]

"through" is the share of the jet's outline that no hull covers, and "air" the hull area outside the outline as a share of
the same outline. The game leaves the canopy's own hull off until the canopy is thrown, so it does not count. Gear doors, pylons, guns and the tail hook have no hull here on purpose and are left out of the outline.
Writes hull_coverage.png beside proxies.npz: grey is covered, red lets shots through, blue is hull over open air.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial import ConvexHull

CELL = 0.01  # metres
VIEWS = {"side": (0, 1, 0), "front": (1, 0, 0), "above": (0, 0, 1), "front quarter": (1, 1, 0), "behind and above": (1, 0, 0.5),
         "side and above": (0, 1, 1), "side and below": (0, 1, -1)}

folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent
shapes, hulls = np.load(folder / "airframe.npz"), np.load(folder / "proxies.npz")
parts = json.loads((folder / "rig.json").read_text())["parts"]
drawn = [shapes[k + "|v"].astype(float)[shapes[k + "|f"]] for k, p in parts.items()
         if p["material"] in ("Skin", "Frame", "Glass") and not k.startswith(("Door", "Cover", "Pylon_", "Centreline_", "FuelTank", "Gun_", "Pod_", "Hook_fairing"))]
drawn = np.concatenate(drawn)
solids = [hulls[k].astype(float) for k in hulls.files if k.startswith("Hull_") and k.endswith("|v") and not k.startswith(("Hull_Canopy|", "Hull_FuelTank_"))]
pictures, worst = [], 0
for name, towards in VIEWS.items():
    towards = np.array(towards, float) / np.linalg.norm(towards)
    across = np.cross((0, 0, 1) if abs(towards[2]) < 0.99 else (0, 1, 0), towards)
    across /= np.linalg.norm(across)
    flat = np.stack((across, np.cross(towards, across)), 1)
    low = (drawn @ flat).reshape(-1, 2).min(0) - 0.2
    size = tuple(int(n) for n in ((drawn @ flat).reshape(-1, 2).max(0) + 0.2 - low) / CELL)
    outline, covered = Image.new("1", size), Image.new("1", size)
    pen = ImageDraw.Draw(outline)
    for triangle in (drawn @ flat - low) / CELL:
        pen.polygon([tuple(p) for p in triangle], fill=1)
    pen = ImageDraw.Draw(covered)
    for solid in solids:
        points = (solid @ flat - low) / CELL
        pen.polygon([tuple(p) for p in points[ConvexHull(points).vertices]], fill=1)
    outline, covered = np.asarray(outline), np.asarray(covered)
    through = (outline & ~covered).sum() / outline.sum()
    worst = max(worst, through)
    print(f"{name:17s} through {through:6.1%}   air {(covered & ~outline).sum() / outline.sum():6.1%}")
    picture = np.full(outline.shape + (3,), 255, np.uint8)
    picture[outline], picture[covered & ~outline], picture[outline & ~covered] = (170, 175, 180), (120, 160, 230), (220, 40, 30)
    pictures.append(Image.fromarray(picture[::-1]))
print(f"worst through {worst:.1%}")
sheet = Image.new("RGB", (max(p.width for p in pictures), sum(p.height + 10 for p in pictures)), (60, 60, 60))
top = 0
for picture in pictures:
    sheet.paste(picture, (0, top))
    top += picture.height + 10
sheet.save(folder / "hull_coverage.png")
