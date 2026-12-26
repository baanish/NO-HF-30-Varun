"""Build the HF-30 Varun skin and control surfaces. Frame: s aft from the nose tip, y right, z up.

The body, intake trunks, spine and root fillets are one smooth implicit surface (marching cubes with field normals).
Wings, canards and fins are lofted airfoil meshes that sit 4 mm proud of the implicit root fillets."""

import os

import fast_simplification
import numpy as np
import trimesh as tm
from designs import DESIGNS, FIN_SEAT
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates
from scipy.sparse import csr_matrix
from skimage.measure import marching_cubes

HERE = os.path.dirname(os.path.abspath(__file__))

DS = 0.005


class Curve:
    def __init__(self, pts, sigma=0.22, L=20.0):
        x = np.array([p[0] for p in pts], float)
        v = np.array([p[1] for p in pts], float)
        g = np.arange(0, L + DS, DS)
        f = (
            PchipInterpolator(x, v)(np.clip(g, x[0], x[-1]))
            if len(x) > 1
            else np.full_like(g, v[0])
        )
        if len(x) > 1 and sigma:
            i0 = int(round(x[0] / DS))
            i1 = min(int(round(x[-1] / DS)), len(g) - 1)
            seg = f[i0 : i1 + 1]
            n = min(int(4 * sigma / DS), len(seg) - 1)
            pad = np.concatenate(
                [2 * seg[0] - seg[n:0:-1], seg, 2 * seg[-1] - seg[-2 : -n - 2 : -1]]
            )
            f[i0 : i1 + 1] = gaussian_filter1d(pad, sigma / DS)[n : n + len(seg)]
        self.f = f

    def __call__(self, s):
        return (
            float(np.interp(s, np.arange(len(self.f)) * DS, self.f))
            if np.isscalar(s)
            else np.interp(s, np.arange(len(self.f)) * DS, self.f)
        )


def smin(a, b, k):
    h = np.maximum(k - np.abs(a - b), 0) / k
    return np.minimum(a, b) - h**3 * k / 6


def smax(a, b, k):
    return -smin(-a, -b, k)


class Lobe:
    KEYS = ("yc", "zc", "w", "hu", "hl", "n", "mu", "ml")

    def __init__(self, table, cols, const, sigma=0.22):
        s = [r[0] for r in table]
        self.c = {}
        for k in self.KEYS:
            if k in cols:
                j = cols.index(k) + 1
                self.c[k] = Curve([(r[0], r[j]) for r in table], sigma)
            else:
                self.c[k] = Curve(
                    [(0, const.get(k, {"yc": 0, "n": 2, "mu": 2, "ml": 2}.get(k, 0)))]
                )
        self.s0, self.s1 = s[0], s[-1]

    def p(self, s):
        return {k: self.c[k](s) for k in self.KEYS}

    def field(self, s, Y, Z, grow=0.0):
        if np.isscalar(s) and (s < self.s0 or s > self.s1):
            return np.full(Y.shape, 9.0)
        q = self.p(s)
        w = q["w"] + grow
        if np.isscalar(w) and w < 0.004:
            return np.sqrt((Y - q["yc"]) ** 2 + (Z - q["zc"]) ** 2)
        up = Z > q["zc"]
        h = np.maximum(np.where(up, q["hu"], q["hl"]) + grow, 0.004)
        m = np.where(up, q["mu"], q["ml"])
        n = q["n"]
        a = np.maximum(np.abs(Y - q["yc"]) / w, 1e-5)
        b = np.maximum(np.abs(Z - q["zc"]) / h, 1e-5)
        g = a**n + b**m
        p = (n + m) / 2
        r = g ** (1 / p)
        gr = r / (p * g) * np.sqrt((n * a ** (n - 1) / w) ** 2 + (m * b ** (m - 1) / h) ** 2)
        return (r - 1) / np.maximum(gr, 1e-6)


def yt(x):
    return 5 * (0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x**2 + 0.2843 * x**3 - 0.1036 * x**4)


class Surf:
    """A lifting surface. le and te are (t, s) lists along the span direction; tc is (t, thickness / chord)."""

    def __init__(self, d):
        self.d = d
        self.y0, self.z0 = d["y0"], d["z0"]
        self.phi = np.radians(d["phi"])
        self.tip = d["le"][-1][0]
        T = np.arange(-0.5, self.tip + 0.005, 0.005)
        self.T = T

        def mk(p, sg):
            v = np.interp(T, [q[0] for q in p], [q[1] for q in p])
            if sg:
                n = int(4 * sg / 0.005)
                g = gaussian_filter1d(
                    np.concatenate(
                        [np.full(n, v[0]), v, v[-1] + (v[-1] - v[-2]) * np.arange(1, n + 1)]
                    ),
                    sg / 0.005,
                )[n : n + len(T)]
                u = np.clip((T - d.get("smooth_to", 99)) / 0.3 + 1, 0, 1)
                v = g * (1 - u) + v * u
            return v

        self.LE = mk(d["le"], d.get("le_smooth", 0))
        self.TE = mk(d["te"], d.get("te_smooth", 0))
        self.TC = mk(d["tc"], 0.15)
        self.h = d.get("hinge", 1.0)

    def at(self, t):
        return (
            np.interp(t, self.T, self.LE),
            np.interp(t, self.T, self.TE),
            np.interp(t, self.T, self.TC),
        )

    def local(self, Y, Z):
        c, s = np.cos(self.phi), np.sin(self.phi)
        return (Y - self.y0) * c + (Z - self.z0) * s, -(Y - self.y0) * s + (Z - self.z0) * c

    def world(self, t, q):
        c, s = np.cos(self.phi), np.sin(self.phi)
        return self.y0 + t * c - q * s, self.z0 + t * s + q * c

    def field(self, s, Y, Z, inset=0.004):
        t, q = self.local(Y, Z)
        le, te, tc = self.at(t)
        c = te - le
        x = (s - le) / c
        h = yt(np.clip(x, 0, 1)) * tc * c - inset
        dle = np.gradient(self.LE, self.T)
        cf = 1 / np.sqrt(1 + np.interp(t, self.T, dle) ** 2)
        p = np.maximum(
            np.maximum((le - s) * cf, s - te),
            np.maximum(t - self.tip, self.d.get("t_min", -0.5) - t),
        )
        end = np.maximum(s - te + 0.14, 0)
        rounded = np.hypot(q, 0.47 * end)
        return np.where(p > 0, np.hypot(np.maximum(p, 0), rounded), np.maximum(rounded - h, p))

    def loft(self, t0, t1, x0, x1, gap=0.0, lead="nose"):
        """Closed solid between span t0..t1 and chord fractions x0..x1."""
        start, stop = t0, t1
        knots = [k for k, _ in self.d["le"] + self.d["te"]]
        if self.d["phi"] == 90:
            start, stop = self.d["t0"], self.tip
            knots.extend(self.d["flaps"][0])
        nt = max(int(np.ceil((stop - start) / 0.145)), 2)
        span = np.linspace(start, stop, nt + 1)
        ts = np.unique([t0, t1] + [t for t in [*span, *knots] if t0 < t < t1])
        u = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, 21))
        rings = []
        for t in ts:
            le, te, tc = self.at(t)
            c = te - le
            a = x0 + (gap / c if x0 > 0 else 0)
            xs = a + (x1 - a) * (u if x0 == 0 else np.linspace(0, 1, 21) ** 1.3)
            hh = yt(xs) * tc * c
            if x0 > 0 and gap > 0:
                r = hh[0]
                k = np.clip((xs - a) * c / max(r, 1e-4), 0, 1)
                hh = hh * np.sqrt(1 - (1 - k) ** 2)
            if x1 >= 1:
                hh = np.maximum(hh, 0.003)
            S = le + xs * c
            up = np.stack([S, np.full_like(S, t), hh], 1)
            lo = np.stack([S, np.full_like(S, t), -hh], 1)
            rings.append(np.concatenate([up, lo[::-1]]))
        R = np.array(rings)
        m = R.shape[1]
        V = R.reshape(-1, 3)
        F = []
        for i in range(len(ts) - 1):
            j = np.arange(m)
            j2 = (j + 1) % m
            a = i * m
            b = a + m
            F.append(np.stack([a + j, a + j2, b + j2], 1))
            F.append(np.stack([a + j, b + j2, b + j], 1))
        for i, fl in ((0, 0), (len(ts) - 1, 1)):
            o = i * m
            k = m // 2
            for j in range(k - 1):
                f = np.array(
                    [[o + j, o + m - 1 - j, o + m - 2 - j], [o + j, o + m - 2 - j, o + j + 1]]
                )
                F.append(f[:, ::-1] if fl else f)
        F = np.concatenate(F)
        y, z = self.world(V[:, 1], V[:, 2])
        V = np.stack([V[:, 0], y, z], 1)
        if self.d.get("y0") == 0.88:
            V[:, 2] -= 0.20 * np.clip((0.91 - V[:, 1]) / 0.19, 0, 1) ** 1.5
        vol = np.einsum("ij,ij->i", V[F[:, 0]], np.cross(V[F[:, 1]], V[F[:, 2]])).sum()
        return V, (F if vol > 0 else F[:, ::-1])


def clip(V, N, X, T, g):
    """Splits a triangle mesh on the scalar g at its vertices. Returns the g < 0 side and the g >= 0 side."""
    out = []
    for sg in (1, -1):
        h = g * sg if sg == 1 else -g
        ins = h < 0
        cnt = ins[T].sum(1)
        keep = T[cnt == 3]
        nv, nn, nx = [V], [N], [X]
        base = len(V)
        extra = []
        for c in (1, 2):
            t = T[cnt == c]
            if not len(t):
                continue
            i = ins[t]
            r = np.argmax(i if c == 1 else ~i, 1)
            t = np.stack([t[np.arange(len(t)), (r + k) % 3] for k in range(3)], 1)

            def cut(a, b):
                w = (h[a] / (h[a] - h[b]))[:, None]
                nv.append(V[a] + w * (V[b] - V[a]))
                nn.append(N[a] + w * (N[b] - N[a]))
                nx.append(X[a] + w * (X[b] - X[a]))
                nonlocal_base[0] += len(a)
                return np.arange(nonlocal_base[0] - len(a), nonlocal_base[0])

            nonlocal_base = [base]
            e1 = cut(t[:, 0], t[:, 1])
            e2 = cut(t[:, 0], t[:, 2])
            base = nonlocal_base[0]
            extra += (
                [np.stack([t[:, 0], e1, e2], 1)]
                if c == 1
                else [np.stack([e1, t[:, 1], t[:, 2]], 1), np.stack([e1, t[:, 2], e2], 1)]
            )
        F = np.concatenate([keep] + extra)
        VV, NN, XX = map(np.concatenate, (nv, nn, nx))
        u, inv = np.unique(F, return_inverse=True)
        out.append((VV[u], NN[u], XX[u], inv.reshape(-1, 3)))
    return out


def inlet_wall(trunk, lip, s, y, z, sharpen=False):
    plane = lip["s"] + lip["kz"] * (z - lip["z"]) + lip["ky"] * (y - lip["y"])
    cut = 0.88 * (plane - s)
    outer = trunk.field(s, y, z)
    width = lip["wall"] + 0.10 * np.clip((s - lip["s"] - 0.3) / lip["depth"], 0, 1)
    inner = trunk.field(s, y, z, -width)
    radius = (inner - outer) * 0.5
    if sharpen:
        return np.hypot((outer + radius) ** 2, np.maximum(cut + radius, 0) ** 2) ** 0.5 - radius
    return np.hypot(outer + radius, np.maximum(cut + radius, 0)) - radius


def split_edges(vertices, normals, attrs, faces, rim, length, bend, passes):
    near = rim[faces].any(1)
    local = faces[near]
    for _ in range(passes):
        edges = np.sort(local[:, [[0, 1], [1, 2], [2, 0]]], 2)
        pairs, index = np.unique(edges.reshape(-1, 2), axis=0, return_inverse=True)
        a, b = pairs.T
        split = rim[a] & rim[b] & (
            (np.linalg.norm(vertices[a] - vertices[b], axis=1) > length)
            | (np.linalg.norm(normals[a] - normals[b], axis=1) > bend)
        )
        mid = np.full(len(pairs), -1)
        mid[split] = len(vertices) + np.arange(split.sum())
        extra = pairs[split]
        vertices, normals, attrs = [
            np.vstack((q, q[extra].mean(1))) for q in (vertices, normals, attrs)
        ]
        rim = np.r_[rim, np.ones(len(extra), bool)]
        mids = mid[index].reshape(-1, 3)
        triangles = []
        for face, row in zip(local, mids):
            count = np.sum(row >= 0)
            if not count:
                triangles.append(face)
                continue
            first = (np.argmax(row < 0) + 1) % 3 if count == 2 else np.argmax(row >= 0)
            i, j, k = np.roll(face, -first)
            p, q, r = np.roll(row, -first)
            if count == 1:
                triangles.extend([(i, p, k), (p, j, k)])
            elif count == 2:
                triangles.extend([(i, p, k), (p, j, q), (p, q, k)])
            else:
                triangles.extend([(i, p, r), (j, q, p), (k, r, q), (p, q, r)])
        local = np.array(triangles)
    return vertices, normals, attrs, np.vstack((faces[~near], local))


def round_inlet(vertices, normals, trunk, lip):
    x, y, z = vertices.T
    offset = x - lip["s"] - lip["ky"] * (y - lip["y"]) - lip["kz"] * (z - lip["z"])
    mask = (np.abs(offset) < 0.18) & (y > 0.84) & (z < 0.18)
    points = vertices[mask]

    def field(p):
        return inlet_wall(trunk, lip, *p.T, sharpen=True)

    weight = np.clip((y[mask] - 0.84) / 0.08, 0, 1)
    weight *= np.clip((0.18 - np.abs(offset[mask])) / 0.06, 0, 1)
    wall = inlet_wall(trunk, lip, *points.T)
    weight *= np.clip((0.019 - wall) / 0.014, 0, 1)
    weight *= np.clip(np.maximum((0.14 - z[mask]) / 0.09, (y[mask] - 1.08) / 0.09), 0, 1)
    for _ in range(3):
        grad = np.stack([field(points + a) - field(points - a) for a in np.eye(3) * 0.0002], 1)
        grad /= np.maximum(np.linalg.norm(grad, axis=1, keepdims=True), 1e-9)
        points -= field(points)[:, None] * grad
    vertices[mask] += weight[:, None] * (points - vertices[mask])
    normals[mask] += weight[:, None] * (grad - normals[mask])
    normalize = np.linalg.norm(normals[mask], axis=1, keepdims=True)
    normals[mask] /= np.maximum(normalize, 1e-9)


def fair_skin(vertices, normals, field, origin, vox, lip, trunk):
    def ease(value):
        t = np.clip(value, 0, 1)
        return t * t * (3 - 2 * t)

    x, y, z = vertices.T
    offset = x - lip["s"] - lip["ky"] * (y - lip["y"]) - lip["kz"] * (z - lip["z"])
    nose = ease((x - 0.12) / 0.60) * ease((5.24 - x) / 0.86) * ease((z + 0.45) / 0.26)
    bump = ease((0.43 - abs(x - 4.05)) / 0.29) * ease((0.27 - abs(z + 0.20)) / 0.17)
    bump *= ease((y - 0.64) / 0.12)
    cheek = ease((x - 4.04) / 0.55) * ease((6.97 - x) / 0.48)
    cheek *= ease((y - 0.65) / 0.17) * ease((0.43 - z) / 0.20)
    upper = ease((1.33 - y) / 0.15) * ease((z - 0.008) / 0.092)
    outer = ease((offset - 0.025) / 0.16) * ease((normals[:, 1] - 0.22) / 0.35)
    region = field[: int(7.5 / vox), 1 : int(1.95 / vox)].copy()
    a = np.arange(region.shape[1])[:, None] * vox
    b = np.arange(region.shape[2])[None, :] * vox + origin[2]
    plane = lip["s"] + lip["ky"] * (a - lip["y"]) + lip["kz"] * (b - lip["z"])
    for i in range(int(trunk.s0 / vox), len(region)):
        station = i * vox + origin[0]
        solid = np.maximum(plane - station, trunk.field(station, a, b))
        region[i] = np.minimum(region[i], solid)
    for mask, radii, move in [
        (nose, (0.082, 0.064, 0.064), False),
        (cheek * np.maximum(upper, outer), (0.103, 0.052, 0.047), True),
        (bump, (0.156, 0.075, 0.105), False),
    ]:
        active = mask > 0
        coords = ((vertices[active] - origin) / vox - [0, 1, 0]).T
        smooth = gaussian_filter(region, np.array(radii) / vox, mode="mirror")
        grad = np.stack([map_coordinates(g, coords, order=1) for g in np.gradient(smooth)], 1)
        grad /= np.maximum(np.linalg.norm(grad, axis=1, keepdims=True), 1e-9)
        align = np.sum(grad * normals[active], axis=1)
        w = (mask[active] * ease((align - 0.56) / 0.32))[:, None]
        normals[active] += w * (grad - normals[active])
        normals[active] /= np.linalg.norm(normals[active], axis=1, keepdims=True)
        if move:
            error = map_coordinates(smooth, coords, order=1)
            behind_lip = ease((offset[active] - 0.022) / 0.09) * ease((0.28 - z[active]) / 0.09)
            shift = 0.003 * np.tanh(error / 0.003) * upper[active] * behind_lip
            vertices[active] -= w * shift[:, None] * grad


def fair_corners(vertices, normals, attrs, faces, lip):
    def band(value, centre, width, fade):
        t = np.clip((width - abs(value - centre)) / fade, 0, 1)
        return t * t * (3 - 2 * t)

    def influence(v):
        x, y, z = v.T
        upper = band(x, lip["s"] - 0.15, 0.80, 0.32) * band(y, 1.06, 0.43, 0.16)
        lower = band(x, lip["s"] + 0.195, 0.65, 0.28) * band(y, 0.966, 0.32, 0.135)
        corner = upper * band(z, 0.05, 0.22, 0.11) + lower * band(z, -0.61, 0.175, 0.09)
        nose = band(x, 0.72, 0.705, 0.18) * np.clip(y / 0.075, 0, 1)
        return np.maximum(corner, 0.54 * nose)

    mask = influence(vertices) > 0.015
    v, n, a, f = split_edges(vertices, normals, attrs, faces, mask, 0.025, 0.16, 1)
    weight = influence(v)[:, None]
    local = f[weight[f, 0].max(1) > 0]
    i, j = local.ravel(), np.roll(local, 1, axis=1).ravel()
    adjacency = csr_matrix((np.ones(len(i)), (i, j)), shape=(len(v), len(v)))
    adjacency += adjacency.T
    degree = np.maximum(adjacency.sum(1).A, 1)
    original = v.copy()
    for _ in range(6):
        v += 0.44 * weight * (adjacency @ v / degree - v)
    for _ in range(10):
        p, q, r = v[local].transpose(1, 0, 2)
        folded = np.sum(np.cross(q - p, r - p) * n[local].mean(1), axis=1) < 0
        if not folded.any():
            break
        affected = np.unique(local[folded])
        v[affected] = 0.5 * (v[affected] + original[affected])
    geometric = tm.Trimesh(v, local, process=False).vertex_normals
    n += weight * (geometric - n)
    for _ in range(2):
        n += 0.4 * weight * (adjacency @ n / degree - n)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    face = np.cross(q - p, r - p)
    face /= np.maximum(np.linalg.norm(face, axis=1, keepdims=True), 1e-12)
    alignment = np.einsum("ijk,ik->ij", n[local], face)
    i, j = np.nonzero(alignment < 0.05)
    np.add.at(n, local[i, j], face[i] * (0.05 - alignment[i, j, None]))
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    return v, n, a, f


def build(key, vox):
    D = DESIGNS[key]
    main = Lobe(D["body"], D["body_cols"], D["body_const"])
    spine = Lobe(D["spine"], D["spine_cols"], D["spine_const"])
    can = Lobe(D["canopy"], D["canopy_cols"], D["canopy_const"], 0.12)
    trunk = Lobe(D["trunk"], D["trunk_cols"], D["trunk_const"], 0.25)
    surf = {k: Surf(v) for k, v in D["surfaces"].items()}
    K = D["blend"]
    lip = D["lip"]
    s = np.arange(-0.03, D["tail"] + 0.05, vox)
    y = np.arange(-1, int(D["ymax"] / vox) + 1) * vox
    z = np.arange(D["zmin"], D["zmax"], vox)
    Y, Z = np.meshgrid(y, z, indexing="ij")
    AY = np.abs(Y)
    F = np.zeros((len(s),) + Y.shape, np.float32)
    GC = np.full(F.shape, 9.0, np.float32)
    for i, si in enumerate(s):
        if si < 0:
            F[i] = np.sqrt(si**2 + AY**2 + (Z - main.p(0)["zc"]) ** 2)
            continue
        b = main.field(si, AY, Z)
        if spine.s0 <= si <= spine.s1:
            b = smin(b, spine.field(si, AY, Z), K["spine"])
        core = b
        if D.get("bump") and abs(si - D["bump"][0]) < D["bump"][3]:
            q = D["bump"]
            e = np.sqrt(max(1 - ((si - q[0]) / q[3]) ** 2, 1e-4))
            r = np.sqrt(
                (np.maximum(AY - q[1], AY - q[1]) / (q[4] * e)) ** 2
                + ((Z - q[2]) / (q[5] * e)) ** 2
            )
            core = smin(
                core, (r - 1) * min(q[4], q[5]) * e, 0.18 if len(q) < 7 else 0.01 + q[6] * e**4
            )
        f = core
        if trunk.s0 <= si <= trunk.s1:
            k = np.interp(
                si, [lip["s"] - 0.3, lip["s"] + 0.3, lip["s"] + 2.2], [0.02, 0.06, K["trunk"]]
            )
            if si < lip["s"] + lip["depth"]:
                wall = inlet_wall(trunk, lip, si, AY, Z)
                f = smin(core, wall, k)
            else:
                f = smin(core, trunk.field(si, AY, Z), k)
        for name, sf in surf.items():
            if not sf.d.get("fillet"):
                continue
            w = sf.field(si, AY, Z)
            t, q = sf.local(AY, Z)
            if name == "wing":
                outer = np.clip((t - 1.30) / 0.32, 0, 1)
                fade = outer * outer * (3 - 2 * outer)
                w = w + fade * 0.24
                taper = np.clip((si - 5.02) / 0.76, 0, 1)
                w += (1 - taper) * np.clip((AY - 0.98) / 0.30, 0, 1) * 0.13
            else:
                w = np.where(t > 0.65, 9, w)
            f = smin(f, w, sf.d["fillet"])
            for t0, t1 in sf.d["flaps"][:1]:
                le, te, _ = sf.at(t)
                hs = le + sf.h * (te - le)
                f = np.maximum(
                    f, np.minimum(np.minimum(si - hs + 0.0, t - t0 + 0.02), 0.12 - np.abs(q))
                )
        cf = can.field(si, AY, Z)
        if can.s0 <= si <= can.s1:
            GC[i] = cf - f
            f = smin(f, cf, K["canopy"])
        f = np.maximum(f, si - D["tail"] - D.get("tail_rake", 0) * Z)
        F[i] = f
    shoulder = (s > 5.1) & (s < 8.65)
    fade = np.clip(np.minimum((s[shoulder] - 5.42) / 0.58, (8.4 - s[shoulder]) / 0.88), 0, 1)
    weight = (fade**2 * (3 - 2 * fade))[:, None, None] * np.exp(
        -(((AY - 1.36) / 0.25) ** 4) - ((Z - 0.025) / 0.30) ** 4
    )
    smooth = gaussian_filter(F[shoulder], np.array([0.14, 0.026, 0.049]) / vox)
    F[shoulder] += weight * (smooth - F[shoulder])
    rear = s > 11.75
    fin = np.exp(-(((Z - 0.59) / 0.19) ** 4) - (Y / 0.23) ** 4)
    wing = np.exp(-(((AY - 1.03) / 0.28) ** 4) - ((Z - 0.18) / 0.22) ** 4)
    weight = np.clip((s[rear, None, None] - 12.0) / 0.42, 0, 1) * (fin + wing)
    weight *= np.clip((13.36 - s[rear, None, None]) / 0.15, 0, 1)
    smooth = gaussian_filter(F[rear, 1:], 0.054 / vox, mode="mirror")
    F[rear, 1:] += weight[:, 1:] * (smooth - F[rear, 1:])
    height, slope = FIN_SEAT
    for i in np.flatnonzero((s > 11.8) & (s < 13.45)):
        depth = height - slope * s[i] - Z
        width = 0.006 + 0.05 * (13.15 - s[i])
        post = AY - width - 0.64 * np.clip(depth, 0, 0.25) ** 1.5
        end = s[i] - 13.108 - 0.68 * depth
        support = smax(post, end, 0.042)
        support = np.maximum(support, np.maximum(0.43 - Z, -depth - 0.09))
        fade = np.clip((s[i] - 11.8) / 0.61, 0, 1)
        F[i] += fade**2 * (3 - 2 * fade) * (smin(F[i], support, 0.09) - F[i])
    F[rear, 0] = F[rear, 2]
    V, T, _, _ = marching_cubes(F, 0.0, allow_degenerate=False)
    G = np.gradient(F)
    N = np.stack([map_coordinates(g, V.T, order=1) for g in G], 1)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
    W = np.stack([s[0] + V[:, 0] * vox, y[0] + V[:, 1] * vox, z[0] + V[:, 2] * vox], 1)
    fn = np.cross(W[T[:, 1]] - W[T[:, 0]], W[T[:, 2]] - W[T[:, 0]])
    if np.einsum("ij,ij->i", fn, N[T[:, 0]]).sum() < 0:
        T = T[:, ::-1]
    V, T = fast_simplification.simplify(W.astype(float), T.astype(np.int32), target_count=39000)
    coords = ((V - np.array([s[0], y[0], z[0]])) / vox).T
    gc = map_coordinates(GC, coords, order=1, mode="nearest")
    N = np.stack([map_coordinates(g, coords, order=1, mode="nearest") for g in G], 1)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
    W = V
    X = np.stack([gc, np.zeros_like(gc)], 1)
    (W, N, X, T), _ = clip(W, N, X, T, -W[:, 1])
    x, span, h = W.T
    distance = x - lip["s"] - lip["ky"] * (span - lip["y"]) - lip["kz"] * (h - lip["z"])
    rim = (abs(distance) < 0.063) & (span > 0.84) & (h < 0.18)
    rim[rim] = abs(inlet_wall(trunk, lip, *W[rim].T)) < 0.016
    W, N, X, T = split_edges(W, N, X, T, rim, 0.021, 0.16, 2)
    round_inlet(W, N, trunk, lip)
    fair_skin(W, N, F, np.array([s[0], y[0], z[0]]), vox, lip, trunk)
    W, N, X, T = fair_corners(W, N, X, T, lip)
    N[np.abs(W[:, 1]) < 1e-6, 1] = 0
    parts = {}
    c = D["glass"]
    bow = np.abs(W[:, 0] - (c["bow"] + c["bow_k"] * (W[:, 2] - c["sill"]))) - c["band"]
    aft = W[:, 0] - c["rear"] + 0.92 * W[:, 1] ** 2
    shoulder = np.clip((W[:, 0] - 3.15) / 0.34, 0, 1)
    sill = c["sill"] + 0.104 * np.maximum(W[:, 0] - 3.26, 0) ** 2 - W[:, 2]
    front_edge = smax(X[:, 0] + 0.012, sill, 0.055)
    zone = smax(front_edge * (1 - shoulder) + sill * shoulder, aft, 0.24)
    X = np.stack([zone, bow], 1)
    (cz, skin) = clip(W, N, X, T, zone)
    parts["skin"] = skin

    def combine(a, b):
        return tuple(
            np.vstack((x, y if i != 3 else y + len(a[0]))) for i, (x, y) in enumerate(zip(a, b))
        )

    def arch(u):
        return u[0][:, 0] - c["bow"] - c["bow_k"] * (u[0][:, 2] - c["sill"])

    pane, border = clip(*cz, cz[2][:, 0] + c["rim"])
    clear, archback = clip(*pane, arch(pane) - c["band"])
    front, band = clip(*clear, arch(clear) + c["band"])
    parts["glass"] = combine(front, archback)
    parts["frame"] = combine(border, band)
    out = {}
    for k, (v, n, x, t) in parts.items():
        if k in ("glass", "frame"):
            n[:, 1] = np.clip(n[:, 1], -8 * np.abs(v[:, 1]), 8 * np.abs(v[:, 1]))
        m = len(v)
        vm = v * [1, -1, 1]
        nm = n * [1, -1, 1]
        out[k] = (
            np.concatenate([v, vm]),
            np.concatenate([t, t[:, ::-1] + m]),
            np.concatenate([n, nm]),
        )

    def add(name, V, F, mirror=True):
        out[name] = (V, F, None)
        if mirror:
            out[name + "_m"] = (V * [1, -1, 1], F[:, ::-1], None)

    for name, sf in surf.items():
        mir = not (sf.y0 == 0 and abs(sf.phi - np.pi / 2) < 1e-6)
        d = sf.d
        t0 = d.get("t0", 0)
        tip = sf.tip
        if d.get("flaps"):
            cuts = [t0] + ([d["fold"] - 0.012, d["fold"] + 0.012] if d.get("fold") else []) + [tip]
            for i in range(0, len(cuts), 2):
                add(f"{name}_box{i // 2}", *sf.loft(cuts[i], cuts[i + 1], 0, sf.h), mirror=mir)
            for i, (a, b) in enumerate(d["flaps"]):
                add(
                    f"{name}_flap{i}",
                    *sf.loft(a + 0.012, b - 0.012, sf.h, 1, gap=0.018),
                    mirror=mir,
                )
            for i, (a, b) in enumerate(d.get("fixed", [])):
                gap = 0 if name == "fin" else 0.018
                add(f"{name}_fix{i}", *sf.loft(a, b, sf.h, 1, gap=gap), mirror=mir)
        else:
            add(name + "_whole", *sf.loft(t0, tip, 0, 1), mirror=mir)
        if d.get("flaps"):
            LV, LF = sf.loft(t0 + 0.02, tip - 0.02, sf.h - 0.024, sf.h + 0.009)
            q = sf.local(LV[:, 1], LV[:, 2])
            thickness = 0.45
            if name == "fin":
                le, te, _ = sf.at(q[0])
                aft = le + sf.h * (te - le)
                LV[:, 0] = aft + (LV[:, 0] - aft) * 0.026 / (0.009 * (te - le))
                thickness += 0.53 * np.clip((aft + 0.016 - LV[:, 0]) / 0.013, 0, 1)
            y2, z2 = sf.world(q[0], q[1] * thickness)
            add("line_" + name, np.stack([LV[:, 0], y2, z2], 1), LF, mirror=mir)
            for index, t in enumerate(sorted(set(u for pair in d["flaps"] for u in pair))):
                V, T = sf.loft(t - 0.022, t + 0.022, sf.h, 0.999)
                uv = sf.local(V[:, 1], V[:, 2])
                thickness = 0.36
                if name == "fin":
                    thickness += 0.60 * np.clip(1 - abs(uv[0] - t) / 0.022, 0, 1)
                V[:, 1], V[:, 2] = sf.world(uv[0], uv[1] * thickness)
                add("gasket_" + name + str(index), V, T, mirror=mir)
    np.savez_compressed(
        os.path.join(HERE, "raw.npz"),
        **{f"{k}|{p}": a for k, v in out.items() for p, a in zip("vfn", v) if a is not None},
    )


if __name__ == "__main__":
    build("D", 0.014)
