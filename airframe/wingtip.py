"""Fixed wingtip rails. Coordinates are metres aft, starboard and up."""

import numpy as np
import trimesh as tm

height = 0.0682
tip = 4.348


def wingtip(tag):
    sign = 1 if tag == "R" else -1
    origin = [10.21, sign * tip, height]

    def shell(sections, profile):
        rows = []
        for s, inner, outer, rise in sections:
            rows.extend((s, sign * (inner + u * (outer - inner)), height + h * rise) for u, h in profile)
        k = len(profile)
        start = np.arange(len(rows) - k)
        end = start - start % k + (start + 1) % k
        faces = [np.c_[start, end, end + k], np.c_[start, end + k, start + k]]
        for ring in (np.arange(k), np.arange(len(rows) - k, len(rows))):
            faces.append(np.c_[ring, np.roll(ring, 1), np.full(k, len(rows))])
            rows.append(np.mean([rows[i] for i in ring], axis=0))
        mesh = tm.Trimesh(rows, np.vstack(faces), process=False)
        mesh.fix_normals()
        assert mesh.is_volume
        return mesh

    beam = shell(
        [
            (9.145, 4.393, 4.422, 0.011),
            (9.164, 4.379, 4.440, 0.024),
            (9.216, 4.366, 4.454, 0.036),
            (9.312, 4.355, 4.467, 0.044),
            (9.510, 4.348, 4.473, 0.050),
            (9.895, 4.342, 4.473, 0.051),
            (10.040, 4.326, 4.473, 0.051),
            (10.510, 4.324, 4.473, 0.051),
            (10.826, 4.331, 4.473, 0.047),
            (10.970, 4.345, 4.462, 0.038),
            (11.040, 4.365, 4.451, 0.028),
        ],
        [(0, -0.27), (0.13, -0.72), (0.34, -0.96), (0.69, -1), (0.93, -0.87),
         (1, -0.65), (1, 0.65), (0.93, 0.87), (0.69, 1), (0.34, 0.96), (0.13, 0.72), (0, 0.27)],
    )
    runner = shell(
        [
            (9.302, 4.447, 4.468, 0.008),
            (9.372, 4.453, 4.493, 0.020),
            (9.432, 4.459, 4.498, 0.023),
            (10.836, 4.459, 4.498, 0.023),
            (10.929, 4.453, 4.491, 0.018),
            (10.977, 4.443, 4.467, 0.008),
        ],
        [(0, -0.79), (0.50, -0.57), (0.71, -1), (1, -1), (1, 1), (0.71, 1), (0.50, 0.57), (0, 0.79)],
    )
    return origin, tm.util.concatenate([beam, runner])
