"""Targeting pod in generator coordinates, with one finish shared by both intakes."""

import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial import Delaunay


PIVOT = 171
ORIGIN = np.array([4.554, 0.638, -0.849])


def finish(path):
    scale = 4
    image = Image.new("RGB", (1024 * scale, 1024 * scale), "#535f69")
    relief = Image.new("L", image.size, 128)
    paint = ImageDraw.Draw(image)
    height = ImageDraw.Draw(relief)

    def box(x, y, w, h, colour, radius=0):
        pen = height if isinstance(colour, int) else paint
        pen.rounded_rectangle([round(t * scale) for t in (x, y, x+w, y+h)], scale * radius, colour)

    def disc(x, y, r, colour):
        height.ellipse([round(t * scale) for t in (x-r, y-r, x+r, y+r)], colour)

    def screw(x, y, r=1.8):
        disc(x, y, r+0.25, 66)
        disc(x, y, r*0.73, 148)
        disc(x, y, r*0.35, 48)

    def seam(x, y, w, h, radius):
        for d, c in [(0, 42), (1.5, 144)]:
            box(x+d, y+d, w-2*d, h-2*d, c, radius-d)
        box(x+1, y+1, w-2, h-2, "#626e77", radius-1)

    box(0, 0, 126, 320, "#464f58")
    box(782, 0, 241, 320, "#555f67")
    for x in [125, 218, 781, 904]:
        box(x-1, 0, 1.7, 320, 25)
        if x in (218, 781):
            for y in range(22, 309, 54):
                screw(x+7, y)
    for x, w in [(266, 161), (480, 204)]:
        seam(x, 121, w, 77, 10)
        for dx in [14, w-14]:
            for y in [130, 189]:
                screw(x+dx, y)
        for dx in [43, w-43]:
            u = x + dx
            box(u-7, 191, 14, 13, 52, 2)
            box(u-5, 192, 10, 8, 205, 1)
            box(u-5, 192, 10, 8, "#838783", 1)
            box(u-4, 193, 8, 3, 118)
    seam(704, 130, 52, 60, 7)
    for y in [140, 180]:
        screw(712, y)
        screw(748, y)
    disc(730, 160, 12, 65)
    disc(730, 160, 9, 165)
    box(723, 158, 14, 3, 77)
    for y in [71, 248]:
        box(218, y, 563, 1, 66)
    for x, h in [(815, 75), (833, 66), (851, 57), (869, 48)]:
        box(x, 160-h/2, 12, h, 28, 4)
        box(x, 160-h/2, 4, h, 174, 2)
        box(x+4, 162-h/2, 7, h-4, "#252e33", 3)
    box(146, 149, 52, 21, "#272e34", 1)
    box(149, 152, 46, 5, "#b96045")
    box(149, 160, 24, 2, "#c6c8be")
    box(149, 165, 37, 1, "#acafa8")
    for r, c in [(47, 95), (43, 142), (19, 80), (16, 129)]:
        disc(462, 416, r, c)
    for a in np.arange(6)*np.pi/3:
        screw(462+57*np.cos(a), 416+57*np.sin(a), 4.4)
    for y in range(335, 498, 12):
        box(594, y, 173, 12, "#171e23")
        box(594, y, 173, 4, "#424b51")
        box(594, y, 173, 4, 215)
    atlas = np.array(image.resize((1024, 1024), Image.Resampling.LANCZOS), dtype=float)
    y, x = np.mgrid[:1024, :1024]
    rng = np.random.default_rng(736)

    def grain(w, h):
        grid = Image.fromarray(rng.standard_normal((h, w)).astype("f"))
        return np.tile(np.asarray(grid.resize((1024, 512), Image.Resampling.BICUBIC)), (2, 1))

    dust = grain(32, 20) + 0.6*grain(105, 80)
    fine = grain(524, 256)
    gloss = 90 - 13*dust + 9*fine + 4*grain(1024, 512)
    atlas += (2.5*dust + 1.5*fine)[:, :, None]
    for start, end, change in [(0, 125, 37), (125, 218, -18), (781, 904, 25), (904, 1024, 12)]:
        gloss[(x >= start) & (x < end) & (y < 320)] += change
    belly = np.clip((y - 209 + 7*dust)/84, 0, 1) * (y < 320)
    gloss -= 37*belly
    atlas += belly[:, :, None]*[11, 8, 5]
    u, v = x-176, y-768
    radius = np.hypot(u, v)
    offset = u * np.sqrt(np.clip(1 - (radius/(364*.52))**2, 0, 1))/.52
    turn = np.exp(-((radius-60+1.2*dust)/4)**2)
    split = np.exp(-((offset+70+1.5*fine)/4)**2) * (radius < 145)
    scuffs = (turn + .6*split) * np.clip(.45+.32*dust+.38*fine, 0, 1)
    gloss += 48*scuffs
    atlas += (10*scuffs)[:, :, None]
    for sx in (156, 182):
        screw(sx, 695)
    box(164, 694, 10, 2, 83, 1)

    for latch in [309, 384, 523, 641]:
        scuff = np.exp(-((x-latch+4*dust)/19)**2-((y-198)/13)**2)
        gloss += 55*scuff
        atlas += (scuff*(6+4*fine))[:, :, None]
    bearing = np.hypot(x-462, y-416)
    atlas[bearing < 69] *= 0.72
    gloss[bearing < 69] += 41
    for start, end in [(266, 427), (480, 684)]:
        gloss[(x >= start) & (x <= end) & (y >= 121) & (y <= 198)] -= 31
    for s in (125, 218, 781, 904):
        wear = np.exp(-abs(x-s-2)/12) * (y < 320)
        atlas *= 1 - (wear * (0.12 + 0.04*dust))[:, :, None]
        gloss += 26*wear
    relief = np.asarray(relief.resize((1024, 1024), Image.Resampling.LANCZOS), float)
    fade = np.clip(.54+.36*dust+.09*fine, .05, 1)
    joint = np.maximum(offset, u*np.sqrt((182+139)/364)/.52) + PIVOT-97.5
    cover = np.hypot(np.maximum(abs(x-169)-14, 0), np.maximum(abs(y-695.5)-5.5, 0))-4.5
    relief -= fade*(20*np.exp(-(joint/2.6)**2)*(radius < 145) + 37*np.exp(-(cover/1.12)**2))
    dy, dx = np.gradient(relief/65)
    normal = np.stack([-dx, dy, np.ones_like(dx)], 2)
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    metal = np.clip((relief-145)*3, 0, 245)
    packed = np.stack([metal, metal, metal, gloss], 2)
    for cx, cy, radius, tint in [(106, 414, 76, [83, 164, 177]), (254, 374, 34, [215, 132, 50]),
                                 (254, 454, 34, [87, 132, 176])]:
        u, v = (x-cx)/radius, (y-cy)/radius
        pupil = np.exp(-(((u-0.12)**2+(v+0.09)**2)/0.35)**4)
        sheen = np.exp(-((v-0.38*u+0.63)/0.53)**2) * (0.84-0.3*u)
        pane = (0.25-0.14*pupil+0.25*sheen)[:, :, None]*tint + sheen[:, :, None]*[32, 27, 28]
        mask = (abs(u) < 1.15) & (abs(v) < 1.15)
        atlas[mask] = pane[mask]
        packed[mask] = [114, 114, 114, 236]
    for i, (colour, metal, shine) in enumerate(FINISH.values()):
        area = np.s_[342+i*24:366+i*24, 302:378]
        atlas[area] = colour + (dust[area]*2)[:, :, None]
        packed[area] = [metal, metal, metal, shine]

    arm = np.s_[520:856, 360:676]
    s, z = x[arm]-300, abs(y[arm]-644)
    edge = np.where(s < PIVOT, 90-np.hypot(s-PIVOT, z), np.interp(s, [171, 228, 338, 355], [90, 92, 109, 111])-z)
    bevel = y[arm] >= 768
    edge[bevel] = 798-y[arm][bevel]
    s[bevel] = (x[arm][bevel]-380)/.85 + 30
    polish = np.exp(-((edge-5+fine[arm])/3)**2)*np.clip(.5+.3*dust[arm]+.3*fine[arm], 0, 1)
    shade = np.clip((s-285+4*dust[arm])/66, 0, 1)**2 + .5*np.exp(-((np.hypot(s-PIVOT, z)-73)/7)**2)
    atlas[arm] += (13*polish-23*shade)[:, :, None]
    packed[arm][:, :, 3] += 53*polish-24*shade

    for centre, edges, colour in [(730, [24, 47], [67, 76, 82]), (810, [9, 18], [49, 57, 63]),
                                  (888, [1, 11], [61, 68, 74]), (952, [46], [48, 56, 61])]:
        band = np.s_[524:1012, centre-14:centre+62]
        t = x[band]-centre
        dist = np.minimum.reduce([abs(t-d) for d in edges])
        nick = np.exp(-(dist/1.6)**2)*np.clip(.52+.26*dust[band]+.28*fine[band], 0, 1)
        grime = np.exp(-np.minimum(abs(t), abs(t-edges[-1]-5))/6)
        atlas[band] = colour + (2.5*dust[band]+1.5*fine[band]+14*nick-15*grime)[:, :, None]
        packed[band][:, :, :3] = (23+58*nick)[:, :, None]
        packed[band][:, :, 3] = 70-11*dust[band]+6*fine[band]+71*nick-24*grime
    Image.fromarray(np.clip(127.5*(normal+1), 0, 255).astype("uint8")).save(path.with_name("varun_pod_n.png"))
    Image.fromarray(np.clip(packed, 0, 255).astype("uint8")).save(path.with_name("varun_pod_metal.png"))
    Image.fromarray(np.clip(atlas, 0, 255).astype("uint8")).save(path)


FINISH = {
    "Steel": ([66, 73, 77], 105, 101),
    "Seal": ([34, 42, 46], 3, 65),
    "Alloy": ([120, 124, 125], 165, 137),
    "Rim": ([49, 57, 63], 88, 136),
    "Arm": ([88, 97, 104], 52, 97),
    "Baffle": ([17, 22, 25], 39, 78),
}


def pod(mapped):
    pieces = {}

    def mesh(name, vertices, faces, material, uv=None):
        points = np.array(vertices, float).reshape(-1, 3)
        faces = np.array(faces, int).reshape(-1, 3)
        pieces[name] = dict(v=points/1000 + ORIGIN, f=faces, mat=material)
        if material in FINISH:
            uv = np.c_[312 + (points[:, 0] % 320)*0.17, 354 + 24*list(FINISH).index(material) - 0.032*points[:, 2]]
        pieces[name]["uv"] = np.array(uv).reshape(-1, 2)[faces] / [1024, -1024] + [0, 1]

    def loft(name, rows, material, uv=None, close=False):
        count = len(rows[0])
        i = np.arange(count*(len(rows)-1))
        j = i + 1 - count*((i+1) % count == 0)
        faces = np.stack([i, j, j+count, i, j+count, i+count], 1).reshape(-1, 3)
        if close:
            rim = [[0, k, k+1] for k in range(1, count-1)]
            faces = np.vstack([faces, np.array(rim)[:, ::-1], np.array(rim)+i.size])
        mesh(name, rows, faces, material, uv)

    count = 44
    a = np.arange(count) * (2*np.pi/count)

    def tube(name, profile, material, band=None):
        rows = [[[x, r*np.cos(t), r*np.sin(t)] for t in a] for x, r in profile]
        if band:
            distance = np.r_[0, np.cumsum(np.linalg.norm(np.diff(profile, axis=0), axis=1))]
            uv = [[[band+d, 768-144*np.arcsin(np.sin(t))] for t in a] for d in distance]
        else:
            uv = [[[(x-300)*0.53+12, 160-96*np.arcsin(np.sin(t))] for t in a] for x, _ in profile]
        loft(name, rows, material, uv)

    tube("Drum", [(411, 191), (538, 192), (542, 193), (546, 192), (1740, 192),
                  (1845, 180), (1972, 163), (2139, 145)], "Atlas")
    tube("Roll", [(342, 116), (344, 162), (347, 167)], "Atlas", 952)
    tube("Boot", [(325, 118), (331, 149), (344, 155)], "Seal")
    tube("Collar", [(346, 165), (346, 179), (352, 187), (375, 187), (380, 182)], "Atlas", 730)
    tube("Joint", [(379, 181), (391, 189), (412, 189)], "Seal")
    tube("Track", [(384, 183), (387, 191), (396, 191)], "Atlas", 810)
    tube("Flange", [(400, 189), (411, 191)], "Atlas", 888)
    tube("Tail", [(2139, 145), (2176, 134), (2176, 120), (2152, 116)], "Steel")
    yz = np.array([np.cos(a), np.sin(a)]).T
    fan = [[0, i, i+1] for i in range(1, count-1)]
    mesh("Exhaust", np.c_[a*0+2152, 116*yz], fan, "Atlas", [680, 416]+78*yz)
    mesh("Neck", np.c_[a*0+342, 116*yz], np.array(fan)[:, ::-1], "Seal")
    fixed = set(pieces)

    def rim(x, yz):
        return np.column_stack((np.full(len(yz), x), yz))

    def rounded(unit, size, exponent):
        return unit / np.sum(abs(unit/size)**exponent, axis=1, keepdims=True)**(1/exponent)

    def latitude(x, inset=0):
        ring = yz*(np.sqrt(182**2-(x-PIVOT)**2)-inset)
        ring[:, 0] = np.clip(ring[:, 0], -139, 139)
        return rim(x, ring)

    plate = rounded(yz, [119, 94], 2.8)
    rows = [rim(12, plate), rim(16, plate*1.045), rim(24, plate*1.09),
            rim(39, 0.56*plate+0.44*latitude(63)[:, 1:]), latitude(61), latitude(79), latitude(93),
            latitude(96, 1.4), latitude(99, 1.4), latitude(102), latitude(123), latitude(145),
            latitude(PIVOT), latitude(196), latitude(221), latitude(245), latitude(267), latitude(287),
            latitude(304), latitude(318), latitude(331), latitude(340)]
    shell = np.array(rows)
    scale = .52*np.sqrt(364/(182+abs(shell[:, :, 1])))
    uv = [176, 768]+(shell[:, :, [0, 2]]-[PIVOT, 0])*[1, -1]*scale[:, :, None]
    for name, span in [("ForeShell", slice(8)), ("AftShell", slice(8, None))]:
        rings = shell[span]
        loft(name, rings, "Atlas", uv[span])
        around = np.roll(rings, -1, axis=1)-np.roll(rings, 1, axis=1)
        normals = np.cross(around, np.gradient(rings, axis=0)).reshape(-1, 3)
        pieces[name]["n"] = normals/np.linalg.norm(normals, axis=1, keepdims=True)
    loft("Split", rows[7:9], "Atlas", uv[7:9])
    mesh("RearShell", rows[-1], fan, "Seal")
    loft("Lip", [rim(x, plate*k) for x, k in [(8, .85), (2, .87), (1, .9), (1, .96), (5, 1)]], "Steel")
    loft("FaceSeal", [rim(5, plate), rim(7, .99*plate), rim(12, plate)], "Seal")

    def disc(name, ring, material, uv=None):
        mesh(name, ring, [[0, i+1, i] for i in range(1, len(ring)-1)], material, uv)

    def circle(segments):
        t = np.arange(segments)*2*np.pi/segments
        return np.c_[np.cos(t), np.sin(t)]

    for i in (3, 8, 14, 19, 25, 30, 36, 41):
        bolt = .93*plate[i]
        unit = circle(8)
        loft(f"Socket{i}", [rim(0, bolt+2*unit), rim(1.1, bolt+4*unit)], "Seal")
        pieces[f"Socket{i}"]["n"] = np.tile(rim(-.96, -.28*unit), (2, 1))
        disc(f"Socket{i}Face", rim(0, bolt+2*unit), "Baffle")

    boundaries = [plate*.85]
    for name, y, z, w, h, exponent, n, cx, cy, scale in [
        ("Camera", -31, 0, 59, 63, 2.6, 28, 106, 414, 76),
        ("Laser", 61, 29, 27, 27, 2, 16, 254, 374, 34),
        ("Return", 61, -30, 23, 23, 2, 16, 254, 454, 34),
    ]:
        unit = circle(n)
        aperture = rounded(unit, [w, h], exponent)
        at = np.array([y, z])
        boundaries.append(at+aperture)
        loft(name+"Frame", [rim(x, at+aperture*k) for x, k in
                            [(11, .87), (6, .87), (4, .91), (4, .96), (8, 1)]], "Rim")
        depth = 25 if name == "Camera" else 19
        loft(name+"Barrel", [rim(x, at+w*unit*k) for x, k in
                             [(depth, .63), (depth-4, .63), (depth-4, .72), (depth, .76)]]
             + [rim(depth, at+.88*aperture), rim(10, at+.88*aperture)], "Baffle")
        loft(name+"Retainer", [rim(depth-4.5, at+w*unit*.63), rim(depth-4.5, at+w*unit*.68)], "Steel")
        rings = [rim(depth+w*.09*k*k, at+w*unit*k) for k in (.3, .65)]
        uv = np.array([cx, cy])+unit*[scale, -scale]
        loft(name+"Lens", rings, "Coating", [[cx, cy]+(uv-[cx, cy])*k/.65 for k in (.3, .65)])
        disc(name+"Pupil", rings[0], "Coating", [cx, cy]+(uv-[cx, cy])*.3/.65)
        panes = [rim(2+7*k*k, at+k*aperture) for k in (.24, .55, .88)]
        loft(name+"Glass", panes, "Optic", [at+k*aperture for k in (.24, .55, .88)])
        disc(name+"Centre", panes[0], "Optic", at+.24*aperture)

    face = np.concatenate(boundaries)
    triangles = Delaunay(face).simplices
    zone = np.repeat(np.arange(len(boundaries)), list(map(len, boundaries)))
    walls = np.ptp(zone[triangles], axis=1) > 0
    mesh("Face", rim(8, face), triangles[walls, ::-1], "Arm")
    moving = set(pieces)-fixed

    def cap(name, s, z, profile, segments, material, bearing=False):
        ang = np.arange(segments)*2*np.pi/segments
        circle = np.c_[np.cos(ang), -np.sin(ang)]
        rings = [np.c_[s+r*circle[:, 0], ang*0+d, z+r*circle[:, 1]] for d, r in profile]
        loft(name, rings, material)
        disk = [[0, k, k+1] for k in range(1, segments-1)]
        mesh(name+"Face", rings[-1], disk, "Atlas" if bearing else material, [462, 416]+73*circle)

    arc = np.linspace(-np.pi/2, np.pi/2, 13)
    section = np.vstack([[[355, 111], [338, 109], [228, 92]], np.c_[PIVOT-90*np.cos(arc), -90*np.sin(arc)],
                         [[228, -92], [338, -109], [355, -111]]])
    arms = []
    for rad, scale in [(142, 1), (171, 1), (175, 0.94)]:
        x, z = ((section - [240, 0])*scale+[240, 0]).T
        x[[0, -1]] = 355
        reach = np.interp(x, [228, 305, 369], [142, 131, 121]) if rad == 142 else np.sqrt(rad**2-z**2)
        arms.append(np.c_[x, reach, z])
    run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(section, axis=0), axis=1))]
    along = 380+.85*abs(run-run[len(run)//2])
    loft("Yoke", arms[::-1], "Atlas", [np.c_[along, along*0+t] for t in (788, 798, 824)])
    for name, index, material in [("Inner", 0, "Seal"), ("Outer", -1, "Atlas")]:
        row = arms[index]
        middle = len(row)//2
        spine = np.c_[row[:middle, 0], np.full(middle, row[middle, 1]), np.zeros(middle)]
        if name == "Outer":
            spine[:3, 2] = 18
            spine[:3, 1] = np.sqrt(175**2-18**2)
        vertices = np.vstack([row, spine])
        lower = np.arange(len(row), len(vertices))
        faces = []
        if name == "Outer":
            lower[:3] = np.arange(len(vertices), len(vertices)+3)
            vertices = np.vstack([vertices, spine[:3]*[1, 1, -1]])
            for i in range(3):
                u, p = len(row)+i, lower[i]
                faces.append([u, u+1, p])
                if i < 2:
                    faces.append([p, u+1, p+1])
        for i in range(middle):
            u, v = len(row)+i, len(row)+i+1 if i+1 < middle else middle
            j = len(row)-1-i
            faces.extend([[i, i+1, u], [lower[i], j-1, j]])
            if v != middle:
                faces.extend([[u, i+1, v], [lower[i], lower[i+1], j-1]])
        mesh(name, vertices, np.array(faces)[:, ::1 if index == 0 else -1], material, [300, 644]+vertices[:, [0, 2]]*[1, -1])
        if name == "Outer":
            normal = vertices.copy()
            normal[:, 0] = -np.clip((vertices[:, 0]-332)/23, 0, 1)*82
            pieces[name]["n"] = normal/np.linalg.norm(normal, axis=1, keepdims=True)
    cap("BearingBoot", PIVOT, 0, [(138, 82), (145, 82)], 16, "Seal")
    cap("BearingBase", PIVOT, 0, [(149, 73), (172, 73), (176, 69), (178, 64)], 24, "Seal")
    cap("Bearing", PIVOT, 0, [(175, 61), (179, 61), (182, 57), (183, 51)], 32, "Steel", True)

    xs = np.array([5.46, 5.54, 5.71, 5.90, 6.1, 6.29, 6.42])
    widths = np.interp(xs, [5.46, 5.71, 6.29, 6.42], [29, 51, 53, 41])
    skin = []
    for key in ["Intake_R", "Cheek_R", "Centre_shell", "Cockpit_shell"]:
        triangles = mapped[key+"|v"][mapped[key+"|f"]]
        skin.extend(triangles[(triangles[:, :, 0].max(1) >= xs.min()) & (triangles[:, :, 0].min(1) <= xs.max())])
    p, q, r = np.array(skin, float).transpose(1, 0, 2)
    e, f = q-p, r-p
    det = e[:, 0]*f[:, 1] - e[:, 1]*f[:, 0]

    def seat_height(x, y):
        dx, dy = x-p[:, 0], y-p[:, 1]
        with np.errstate(divide="ignore", invalid="ignore"):
            u, v = (dx*f[:, 1]-dy*f[:, 0])/det, (dy*e[:, 0]-dx*e[:, 1])/det
            z = p[:, 2]+u*e[:, 2]+v*f[:, 2]
        height = z[(u >= 0) & (v >= 0) & (u+v <= 1) & (z > -0.7)].min()
        return min((height+0.849)*1000+1, 275.61315)

    shoulder, seal = [], []
    for x, w in zip(xs, widths):
        s = (x-4.554)*1000
        h, j = [seat_height(x, 0.638+t/1000) for t in (-w, w)]
        shoulder.append([[s, w, j-6], [s, -w, h-6], [s, -w, 164], [s, w, 164]])
        seal.append([[s, w, j], [s, 0, seat_height(x, 0.638)], [s, -w, h], [s, -w, h-6], [s, w, j-6]])
    loft("Adapter", shoulder, "Arm", close=True)
    loft("Gasket", seal, "Seal", close=True)
    for i, (x, z) in enumerate([(5.55, 221), (5.72, 214), (5.94, 207)]):
        w = np.interp(x, xs, widths)
        cap(f"Fixing{i}", (x-4.554)*1000, z, [(w-3, 11), (w+3, 11), (w+5, 8)], 8, "Alloy")
    for name, part in list(pieces.items()):
        part["moving"] = name in moving
        if name.startswith(("Inner", "Outer", "Yoke", "Bearing", "Fixing")):
            pieces[name+"Inboard"] = dict(v=part["v"]*[1, -1, 1]+[0, 1.276, 0], f=part["f"][:, ::-1],
                                          uv=part["uv"][:, ::-1], mat=part["mat"], moving=False)
            if "n" in part:
                pieces[name+"Inboard"]["n"] = part["n"]*[1, -1, 1]
    old = np.concatenate([mapped[k] for k in mapped if k.startswith("Pod_R_") and k.endswith("|v")])
    new = np.concatenate([p["v"] for p in pieces.values()])
    for bound in (np.min, np.max):
        np.testing.assert_allclose(bound(old, 0), bound(new, 0), atol=1e-7)
    return pieces


def fit(data, parts, out):
    pieces = pod(data)
    finish(out/"varun_pod.png")
    for key in list(parts):
        if key.startswith("Pod_"):
            del parts[key]
    for side, sign in [("L", -1), ("R", 1)]:
        for name, piece in pieces.items():
            key = f"Pod_{side}_{name}"
            colourable = name == "Adapter"
            material = "Optic" if piece["mat"] == "Optic" else "Pod"
            owner = ("PodHead_" if piece["moving"] else "Cheek_")+side
            parts[key] = dict(owner=owner, material="Skin" if colourable else material, hinge=None)
            if side == "R" and not piece["moving"]:
                parts[key]["option"] = "Pod_R"
            mirror = [1, sign, 1]
            data[key+"|v"] = piece["v"]*mirror
            data[key+"|f"] = piece["f"][:, ::sign]
            if "n" in piece:
                data[key+"|n"] = piece["n"]*mirror
            uv = piece["uv"][:, ::sign]
            if colourable:
                uv = [0.6063, 0.73664] + (uv-0.5)*0.0003
            data[key+"|uv"] = uv
