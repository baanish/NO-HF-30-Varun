# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["numpy", "numba", "opencv-python-headless", "imageio-ffmpeg"]
# ///
"""Draw the Varun's startup schematic. Run uv run tools/boot_video.py and commit unity/Airframe/varun_boot.webm."""

import math
import subprocess
from itertools import pairwise
from pathlib import Path

import cv2 as cv
import numpy as np
from imageio_ffmpeg import get_ffmpeg_exe
from numba import njit

output = Path(__file__).resolve().parents[1] / "unity/Airframe/varun_boot.webm"
w, h = 1024, 512
scale = 3


def panels():
    """Large faces in the Varun's airframe coordinates: metres aft of the nose, starboard, up."""
    result = []

    def loft(rings, closed=False):
        if closed:
            result.extend([rings[0], rings[-1]])
        for a, b in pairwise(rings):
            for i in range(0 if closed else 1, len(a)):
                result.append([a[i - 1], a[i], b[i], b[i - 1]])

    for side in (-1, 1):
        loft([
            [(s, 0, top), (s, side * shoulder, ridge), (s, side * width, chine),
             (s, side * width * 0.8, floor), (s, 0, floor)]
            for s, shoulder, width, top, ridge, chine, floor in [
                (0, 0, 0, -0.22, -0.22, -0.22, -0.22),
                (1.25, 0.31, 0.49, 0.06, 0.01, -0.19, -0.51),
                (2.35, 0.50, 0.78, 0.30, 0.22, -0.08, -0.60),
                (4.25, 0.61, 0.90, 0.48, 0.36, 0, -0.68),
                (5.55, 0.59, 0.98, 0.57, 0.41, 0.04, -0.67),
                (7.60, 0.50, 1.08, 0.57, 0.41, 0.09, -0.61),
                (10.0, 0.47, 1.02, 0.51, 0.37, 0.07, -0.46),
                (12.65, 0.37, 0.90, 0.40, 0.28, 0.02, -0.30),
                (13.70, 0.24, 0.35, 0.26, 0.16, 0.00, -0.16),
            ]
        ])
        loft([
            [(s, 0, top), (s, side * width, base)]
            for s, width, top, base in [
                (1.77, 0.28, 0.22, 0.18), (2.79, 0.64, 0.86, 0.33),
                (4.25, 0.72, 1.10, 0.25), (5.47, 0.54, 0.98, 0.36),
                (7.6, 0.44, 0.82, 0.40), (10, 0.33, 0.71, 0.40), (12.65, 0.22, 0.46, 0.32),
            ]
        ])
        loft([
            [(s, side * y, z + r), (s, side * (y + r), z + r * 0.55),
             (s, side * (y + r), z - r * 0.67), (s, side * y, z - r), (s, side * (y - r), z)]
            for s, y, z, r in [
                (5.15, 0.99, -0.20, 0.44), (7.6, 0.95, -0.15, 0.51),
                (10, 0.71, -0.09, 0.47), (12.65, 0.55, 0, 0.44),
                (13.70, 0.51, 0, 0.42), (14.10, 0.51, 0, 0.35),
            ]
        ], closed=True)
        loft([
            [(lead, side * y, z), (lead + 0.8 * (trail - lead), side * y, z + 0.05),
             (trail, side * y, z), (lead + 0.42 * (trail - lead), side * y, z - 0.05)]
            for y, lead, trail in [(0.88, 4.30, 12.65), (1.50, 6.39, 12.47), (2.8, 7.77, 11.80),
                                   (3.97, 9.02, 11.20), (4.35, 9.98, 11.0)]
            for z in [0.22 - y * 0.035]
        ], closed=True)
        loft([
            [(lead, side * y, z), (trail, side * y, z), (trail - 0.07, side * y, z - 0.075)]
            for y, lead, trail, z in [(0.88, 4.25, 6.15, 0.37), (2.08, 5.42, 6.07, 0.45), (2.3, 5.92, 6.05, 0.47)]
        ], closed=True)
        loft([
            [(s, side * y, 0.07), (s, side * 4.34, 0.12), (s, side * 4.34, 0.02)]
            for s, y in [(9.15, 4.40), (9.51, 4.50), (11.04, 4.45)]
        ], closed=True)
    loft([
        [(lead, 0, z), (hinge, half, z), (trail, 0, z), (hinge, -half, z)]
        for z, lead, trail, half in [(0.50, 8.9, 13.15, 0.11), (1.02, 10.10, 13.23, 0.085),
                                     (2.70, 11.85, 13.47, 0.054), (3.05, 12.58, 13.52, 0.036)]
        for hinge in [lead + 0.76 * (trail - lead)]
    ], closed=True)
    return sorted(result, key=lambda face: -np.mean(face, axis=0)[0])


@njit
def raster(p, faces, ids):
    z = np.full((h * scale, w * scale), -1000, np.float32)
    part = np.zeros((h * scale, w * scale), np.uint16)
    for i in range(len(faces)):
        a, b, c = faces[i]
        x, y = p[a, 0], p[a, 1]
        bx, by = p[b, 0] - x, p[b, 1] - y
        cx, cy = p[c, 0] - x, p[c, 1] - y
        det = bx * cy - by * cx
        if abs(det) < 0.0001:
            continue
        for iy in range(max(0, math.ceil(y + min(0.0, by, cy))), min(h * scale, math.floor(y + max(0.0, by, cy)) + 1)):
            for ix in range(max(0, math.ceil(x + min(0.0, bx, cx))), min(w * scale, math.floor(x + max(0.0, bx, cx)) + 1)):
                r = ((ix - x) * cy - (iy - y) * cx) / det
                if r < 0 or r > 1:
                    continue
                s = ((iy - y) * bx - (ix - x) * by) / det
                if s < 0 or r + s > 1:
                    continue
                q = 1 - r - s
                d = p[a, 2] * q + p[b, 2] * r + p[c, 2] * s
                if d > z[iy, ix]:
                    z[iy, ix] = d
                    part[iy, ix] = ids[i]
    return part


def ease(frame, start, stop):
    t = min(1, max(0, (frame - start) / (stop - start)))
    return t * t * (3 - 2 * t)


def project(points, frame):
    front = ease(frame, 120, 180)
    profile = ease(frame, 210, 240)
    s, y, z = points.T
    s = s - 8.1
    turn = front * math.pi / 2
    a, b = math.cos(turn), math.sin(turn)
    u = (s * a + z * b) * a - y * b
    v = -(s * a + z * b) * b - y * a
    depth = z * a - s * b
    angle = profile * math.pi / 2
    x = u * math.cos(angle) - depth * math.sin(angle)
    depth = depth * math.cos(angle) + u * math.sin(angle)
    zoom = 49 + 11 * front - 2 * profile - 25 * front * (1 - front)
    return np.column_stack((512 + zoom * x, 256 + 12 * front + zoom * v, depth)) * scale


def revealed(frame):
    return np.interp(frame, [0, 1, 6, 18, 28, 43, 66, 95], [14.5, 13.8, 12.8, 11.5, 10.15, 9.0, 5.1, 0])


def movie():
    faces = panels()
    points = np.vstack(faces)
    indices, ids = [], []
    start = 0
    for i, face in enumerate(faces, 1):
        for j in range(1, len(face) - 1):
            indices.append((start, start + j, start + j + 1))
            ids.append(i)
        start += len(face)
    triangles, labels = np.array(indices), np.array(ids)
    station = np.array([np.mean(face, axis=0)[0] for face in faces])
    for i in range(240):
        p = project(points, i)
        count = np.searchsorted(-station, -revealed(i))
        end = np.searchsorted(labels, count, side="right")
        panel = raster(p, triangles[:end], labels[:end])
        lit = (panel > 0) & (panel <= np.searchsorted(-station, -revealed(i - 9)))
        image = np.uint8(lit) * 88
        boundaries = cv.morphologyEx(panel, cv.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
        image[cv.dilate(boundaries, cv.getStructuringElement(cv.MORPH_ELLIPSE, (11, 11))) != 0] = 255
        yield cv.resize(image, (w, h), interpolation=cv.INTER_AREA)


if __name__ == "__main__":
    cv.setNumThreads(2)
    cmd = (
        f"-hide_banner -loglevel error -y -f rawvideo -pix_fmt gray -s {w}x{h} -framerate 60 -i - "
        "-an -pix_fmt yuv420p -c:v libvpx -threads 5 -deadline good -cpu-used 2 -b:v 6M -crf 6 -g 60"
    )
    with subprocess.Popen([get_ffmpeg_exe(), *cmd.split(), output], stdin=subprocess.PIPE) as encoder:
        for image in movie():
            encoder.stdin.write(image.tobytes())
        encoder.stdin.close()
        if encoder.wait():
            raise SystemExit("ffmpeg failed")
