"""
    Cartoon artwork inlaid in a bin box's lid: a 3D sketch drawn flat in a few colours, set flush
    into the lid's top (printed on the bed, so it is the lid's first layers).

    "euv": the toy EUV machine as in the lab's photo, in perspective: on the left at the back the
    laser (blue tile and housing, red keycap, a sparkle at its lens), three purple rays to the
    mirror holder at the front (the disc with its red rim and the black mask, a handle with a blue
    top behind it), reflected to the wafer on the right (white, a grid of dies, the dies the rays
    land on lit purple, a handle with a red top). Each stands on a plain 40 mm cube: no AprilTags,
    which the app's camera would otherwise try to recognise.

    A tiny renderer turns the 3D scene into the flat drawing: convex solids in perspective, front
    to back (a face plane separating two solids says which is in front), each clipped by what is in
    front of it; black outlines on silhouettes and sharp edges, hatching on the sides facing away
    from the light. Drawn as seen from above on the closed lid, centred on the origin, fitted to
    a 176 x 88 mm frame, scaled to fit the lid's top (4 mm from its edges).
"""

from __future__ import annotations

import functools
import math

import numpy as np

from build123d import Circle, Color, Plane, Polygon, Pos, Rectangle, Rot, Sketch, extrude, mirror


ART_FRAME = (176.0, 88.0)  # mm, the drawing's size at scale 1
ART_MARGIN = 4.0  # mm from the lid's edges
ART_DEPTH = 0.6  # mm, inlaid into the lid's top (three 0.2 mm layers)
MIN_SCALE = 0.6  # smaller and the outlines (0.9 mm at scale 1) get too thin to print

ARTS = {"": "None", "euv": "Toy EUV machine"}

COLOURS = {
    "black": Color(0.06, 0.06, 0.06),
    "purple": Color(0.75, 0.25, 0.9),
    "red": Color(0.85, 0.1, 0.08),
    "blue": Color(0.2, 0.35, 0.85),
}
LID_COLOUR = Color(0.95, 0.95, 0.95)  # the lid itself: the white of the cubes and the wafer

RAY = 1.4  # mm, each ray's width
RAY_SPACING = 6.0  # mm between the rays in the 3D sketch (in the scene, before scaling)


def art_scale(width: float, depth: float) -> float:
    """The drawing's scale on a lid of this outside size (no larger than 1.5)."""
    return min((width - 2 * ART_MARGIN) / ART_FRAME[0], (depth - 2 * ART_MARGIN) / ART_FRAME[1], 1.5)


def _union(faces):
    out = None
    for f in faces:
        out = f if out is None else out + f
    return out


def _seg(a, b, w):
    (x0, y0), (x1, y1) = a, b
    return Pos((x0 + x1) / 2, (y0 + y1) / 2) * Rot(0, 0, math.degrees(math.atan2(y1 - y0, x1 - x0))) * \
        Rectangle(math.hypot(x1 - x0, y1 - y0), w)


def _poly(points):
    """A filled polygon, its points made counterclockwise (so it extrudes upwards)."""
    area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]))
    return Polygon(*(points if area > 0 else points[::-1]), align=None)


# --- A tiny 3D sketch renderer: convex solids in perspective, hidden parts removed, black
# outlines on silhouettes and sharp edges, hatching on the sides facing away from the light.

STROKE = 0.9  # mm, outlines in the 3D sketch
HATCH = (0.7, 2.4)  # mm, the hatching's line width and pitch
LIGHT = np.array([-0.5, -0.7, 1.0]) / np.linalg.norm([-0.5, -0.7, 1.0])  # towards the light


class Solid:
    """A convex solid: vertices, faces (vertex indices, colour or None for the lid's white) and
    decals (3D polylines on it: (colour, points, closed, width))."""

    def __init__(self, verts, faces, hatch=True):
        self.v = np.asarray(verts, dtype=float)
        c = self.v.mean(axis=0)
        self.f = []
        for idx, colour in faces:
            if np.dot(_newell(self.v[list(idx)]), self.v[list(idx)].mean(axis=0) - c) < 0:  # normals outwards
                idx = tuple(reversed(idx))
            self.f.append((tuple(idx), colour))
        self.decals = []
        self.hatch = hatch


def _newell(pts):
    n = np.zeros(3)
    for a, b in zip(pts, np.roll(pts, -1, axis=0)):
        n += np.array([(a[1] - b[1]) * (a[2] + b[2]), (a[2] - b[2]) * (a[0] + b[0]), (a[0] - b[0]) * (a[1] + b[1])])
    return n / (np.linalg.norm(n) or 1)


def _frame(normal):
    """Horizontal unit vectors (n, h) for a thing facing `normal` (horizontal), h = z x n."""
    n = np.array([normal[0], normal[1], 0.0])
    n /= np.linalg.norm(n)
    return n, np.array([-n[1], n[0], 0.0])


def _box(centre, size, colour=None, normal=(0, -1), hatch=True, colours=None, shift=0.0):
    """A box standing on z = centre[2] (its bottom), size (along h, along n, up), facing
    `normal` (horizontal), moved `shift` along it. colours: {face name: colour} overrides for
    'top' and 'front'."""
    n, h = _frame(normal)
    cx, cy, z0 = centre
    sx, sy, sz = size
    v = []
    for k in (0, 1):
        for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            p = np.array([cx, cy, z0 + k * sz]) + h * i * sx / 2 + n * (shift + j * sy / 2)
            v.append(p)
    colours = colours or {}
    faces = [((0, 1, 2, 3), colour), ((4, 5, 6, 7), colours.get("top", colour)),
             ((0, 1, 5, 4), colour), ((2, 3, 7, 6), colours.get("front", colour)),
             ((1, 2, 6, 5), colour), ((3, 0, 4, 7), colour)]
    return Solid(v, faces, hatch)


def _frustum(centre, z0, z1, a, b, colour, normal=(0, -1)):
    """A square frustum (a keycap): half-widths a at z0, b at z1."""
    n, h = _frame(normal)
    c = np.array([centre[0], centre[1], 0.0])
    v = [c + h * i * r + n * j * r + np.array([0, 0, z]) for z, r in ((z0, a), (z1, b))
         for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    faces = [((0, 1, 2, 3), colour), ((4, 5, 6, 7), colour), ((0, 1, 5, 4), colour), ((1, 2, 6, 5), colour),
             ((2, 3, 7, 6), colour), ((3, 0, 4, 7), colour)]
    return Solid(v, faces)


def _disc(centre, r, t, normal, face=None, back=None, rim=None, segments=64):
    """An upright disc, centre (x, y, z), facing `normal` (horizontal): face on the +n side."""
    n, h = _frame(normal)
    c = np.asarray(centre, dtype=float)
    ring = [c + h * r * math.cos(a) + np.array([0, 0, r * math.sin(a)])
            for a in np.linspace(0, 2 * math.pi, segments, endpoint=False)]
    v = [p + n * t / 2 for p in ring] + [p - n * t / 2 for p in ring]
    m = segments
    faces = [(tuple(range(m)), face), (tuple(range(m, 2 * m)), back)]
    faces += [((i, (i + 1) % m, m + (i + 1) % m, m + i), rim) for i in range(m)]
    s = Solid(v, faces, hatch=False)
    s.frame = (c, n, h, t)
    return s


class _Camera:
    def __init__(self, eye, target, focal=1.0):
        self.e = np.asarray(eye, dtype=float)
        f = np.asarray(target, dtype=float) - self.e
        self.f = f / np.linalg.norm(f)
        self.r = np.cross(self.f, [0, 0, 1.0])
        self.r /= np.linalg.norm(self.r)
        self.u = np.cross(self.r, self.f)
        self.scale, self.offset = 1.0, np.zeros(2)

    def depth(self, p):
        return float(np.dot(np.asarray(p) - self.e, self.f))

    def __call__(self, p):
        d = np.asarray(p, dtype=float) - self.e
        z = np.dot(d, self.f)
        return tuple(np.array([np.dot(d, self.r) / z, np.dot(d, self.u) / z]) * self.scale + self.offset)

    def fit(self, points, frame):
        xy = np.array([self(p) for p in points])
        lo, hi = xy.min(axis=0), xy.max(axis=0)
        self.scale = min(frame[0] / (hi[0] - lo[0]), frame[1] / (hi[1] - lo[1]))
        self.offset = -(lo + hi) / 2 * self.scale


def _stroke(a, b, w=STROKE):
    if math.dist(a, b) < 1e-6:
        return Pos(*a) * Circle(w / 2)
    return _seg(a, b, w) + Pos(*a) * Circle(w / 2) + Pos(*b) * Circle(w / 2)


def _hatching(region, w, pitch):
    """45 degree lines over a region (2D), clipped to it."""
    bb = region.bounding_box()
    lines = []
    lo, hi = bb.min.X - bb.max.Y, bb.max.X - bb.min.Y
    k = math.floor(lo / pitch)
    while k * pitch <= hi:
        c = k * pitch  # the line x - y = c
        lines.append(_seg((bb.min.Y + c - 1, bb.min.Y - 1), (bb.max.Y + c + 1, bb.max.Y + 1), w))
        k += 1
    return (_union(lines) & region) if lines else None


def _area(x):
    return 0.0 if x is None else sum(f.area for f in x.faces())


def _minus(a, b):
    if a is None or b is None:
        return a
    out = a - b
    return out if _area(out) > 1e-4 else None


def _plus(a, b):
    return b if a is None else a if b is None else a + b


class _Flat:
    """A 2D item (a piece of a ray) at a place in 3D: its points `v` (no faces) for the ordering."""

    def __init__(self, points, colour, face):
        self.v = np.asarray(points, dtype=float)
        self.f = []
        self.colour, self.face = colour, face


def _planes(s):
    return [(_newell(s.v[list(idx)]), s.v[idx[0]]) for idx, _ in s.f]


def _in_front(a, b, pa, pb, eye):
    """True if a is in front of b, False if behind, None if no face plane separates them."""
    for planes, first in ((pa, a), (pb, b)):
        other = b if first is a else a
        for n, p0 in planes:
            d_first = (first.v - p0) @ n
            d_other = (other.v - p0) @ n
            d_eye = (eye - p0) @ n
            if d_first.max() <= 1e-6 and d_other.min() >= -1e-6:  # first inside, other outside this plane
                in_front_other = d_eye > 0  # the eye on the other's side: the other is in front
                return (not in_front_other) if first is a else in_front_other
    return None


def _order(solids, cam):
    """Front to back: for each pair overlapping on the drawing, a face plane separating them
    (both convex) says which is in front; otherwise (they intersect) the nearer centre."""
    n = len(solids)
    planes = [_planes(s) for s in solids]
    xy = [np.array([cam(p) for p in s.v]) for s in solids]
    boxes = [(x.min(axis=0), x.max(axis=0)) for x in xy]
    depth = [np.mean([cam.depth(p) for p in s.v]) for s in solids]
    behind = [set() for _ in range(n)]  # behind[i]: the items in front of i
    for i in range(n):
        for j in range(i + 1, n):
            (lo1, hi1), (lo2, hi2) = boxes[i], boxes[j]
            if (lo1 > hi2 + 1).any() or (lo2 > hi1 + 1).any():
                continue
            if not planes[i] and not planes[j]:
                continue  # two rays: they don't hide each other's lines
            r = _in_front(solids[i], solids[j], planes[i], planes[j], cam.e)
            if r is None:
                r = depth[i] < depth[j]
            if r:
                behind[j].add(i)
            else:
                behind[i].add(j)
    out, done = [], set()
    todo = sorted(range(n), key=lambda k: depth[k])
    while todo:
        ready = [k for k in todo if not (behind[k] - done)]
        # A cycle (only between things that intersect): the one with the fewest left in front of it.
        k = ready[0] if ready else min(todo, key=lambda k: (len(behind[k] - done), depth[k]))
        out.append(solids[k])
        done.add(k)
        todo.remove(k)
    return out


def _render(solids, cam, extras_front=()):
    """Layers (colour or None, faces), front to back, from solids and 2D items: extras_front is
    a list of (colour, face) drawn in front of everything."""
    items = _order(solids, cam)
    covered = None
    out: dict[str, Sketch] = {}
    black = None
    for it in items:
        if isinstance(it, _Flat):
            colour, face = it.colour, it.face
            vis = _minus(face, covered)
            if vis is not None and colour:
                out[colour] = _plus(out.get(colour), vis)
            covered = _plus(covered, face)
            continue
        s = it
        front = []
        for idx, colour in s.f:
            pts = s.v[list(idx)]
            normal = _newell(pts)
            facing = np.dot(normal, pts.mean(axis=0) - cam.e) < 0
            front.append(facing)
        faces2d = {}
        for k, (idx, colour) in enumerate(s.f):
            if not front[k]:
                continue
            pts2 = [cam(p) for p in s.v[list(idx)]]
            area2 = 0.5 * abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts2, pts2[1:] + pts2[:1])))
            if area2 < 0.02:
                continue
            faces2d[k] = _poly(pts2)
        if not faces2d:
            continue
        sil = _union(list(faces2d.values()))
        # Edges: silhouettes (a front and a back face) and sharp edges between front faces.
        edges = {}
        for k, (idx, _) in enumerate(s.f):
            for a, b in zip(idx, idx[1:] + idx[:1]):
                edges.setdefault((min(a, b), max(a, b)), []).append(k)
        strokes = []
        for (a, b), ks in edges.items():
            fr = [front[k] for k in ks]
            if not any(fr):
                continue
            sharp = len(ks) == 1 or not all(fr)
            if not sharp:
                n0, n1 = (_newell(s.v[list(s.f[k][0])]) for k in ks[:2])
                sharp = np.dot(n0, n1) < math.cos(math.radians(25))
            if sharp:
                strokes.append(_stroke(cam(s.v[a]), cam(s.v[b])))
        for k, face in faces2d.items():
            vis = _minus(face, covered)
            if vis is None:
                continue
            colour = s.f[k][1]
            if colour:
                out[colour] = _plus(out.get(colour), vis)
            normal = _newell(s.v[list(s.f[k][0])])
            if s.hatch and np.dot(normal, LIGHT) < -0.05 and _area(vis) > 4:
                black = _plus(black, _hatching(vis, *HATCH))
        for colour, pts, closed, w in s.decals:
            p2 = [cam(p) for p in pts]
            if closed:
                shape = _poly(p2)
            else:
                shape = _union([_stroke(a, b, w) for a, b in zip(p2, p2[1:])])
            vis = _minus(shape & sil, covered)
            if vis is not None:
                if colour == "black":
                    black = _plus(black, vis)
                else:
                    out[colour] = _plus(out.get(colour), vis)
        black = _plus(black, _minus(_union(strokes), covered) if strokes else None)
        covered = _plus(covered, sil)
    layers = list(extras_front) + [("black", [black] if black is not None else [])]
    # The purple decals (lit dies) are inside their faces: in front of the fills, behind the black.
    layers += [(c, [f]) for c, f in out.items()]
    return layers


@functools.lru_cache(maxsize=1)
def _euv():
    """The toy EUV machine as in the lab's photo, as a 3D sketch: layers (colour or None for the
    lid's own white, faces), front to back."""
    cube, tile = 40.0, 4.0
    beam_z = cube + tile + 20.0  # the beam height: 20 mm above the tiles
    laser_at, mirror_at, wafer_at = np.array([-85.0, 55.0]), np.array([-25.0, -55.0]), np.array([110.0, 40.0])

    def to(a, b):
        d = b - a
        return d / np.linalg.norm(d)

    solids = []
    for at, top in ((laser_at, "blue"), (mirror_at, None), (wafer_at, None)):
        solids.append(_box((*at, 0.0), (cube, cube, cube)))  # a plain cube: no tags (cameras would see them)
        solids.append(_box((*at, cube), (cube, cube, tile), colour=top))
    z = cube + tile

    # The laser: a blue housing (the module's part clear, white here) and a red keycap, facing the mirror.
    ln = to(laser_at, mirror_at)
    solids.append(_box((*laser_at, z), (22, 22, 14), "blue", normal=ln))
    solids.append(_box((*laser_at, z + 14), (20, 20, 14), None, normal=ln))
    solids.append(_frustum(laser_at, z + 28, z + 35, 9.0, 6.5, "red", normal=ln))
    aperture = np.array([*(laser_at + ln * 10.0), beam_z])
    solids.append(_disc(aperture + np.array([*(ln * 0.6), 0]), 2.6, 1.2, ln, face="black", back="black", rim="black",
                        segments=24))

    def holder(at, normal, disc_colours, handle_top):
        """A cradle in two halves either side of an upright disc, the disc, a handle behind it."""
        c = np.array([*at, beam_z])
        nn, _ = _frame(normal)
        out = [_box((*at, z), (46, 4, 10), None, normal=normal, shift=s4) for s4 in (3.5, -3.5)]
        disc = _disc(c, 20.0, 3.0, normal, *disc_colours)
        out.append(disc)
        out.append(_box((*at, z + 10), (8, 12, 20), None, normal=normal, shift=-7.5))
        out.append(_box((*at, z + 30), (8, 12, 10), handle_top, normal=normal, shift=-7.5))
        return out, disc

    # The mirror holder: the mirror faces between the laser and the wafer; a black mask in front of it.
    mn = to(mirror_at, laser_at) + to(mirror_at, wafer_at)
    mn = mn / np.linalg.norm(mn)
    parts, _ = holder(mirror_at, mn, ("red", None, "red"), "blue")
    solids += parts
    solids.append(_box((*mirror_at, z + 5), (40, 0.8, 40), "black", normal=mn, shift=2.2))

    # The wafer holder: the wafer faces the mirror, white with a grid of dies, some lit.
    wn = to(wafer_at, mirror_at)
    parts, wafer = holder(wafer_at, wn, (None, None, None), "red")
    solids += parts
    c, n, h, t = wafer.frame
    up = np.array([0, 0, 1.0])
    face_c = c + n * (t / 2 + 0.05)
    pitch = 8.0  # dies larger than the real holder's 5 mm, so the grid reads at this size
    for k in range(-3, 3):
        off = (k + 0.5) * pitch
        if abs(off) < 18.5:
            half = math.sqrt(18.5 ** 2 - off * off)
            wafer.decals.append(("black", [face_c + h * off - up * half, face_c + h * off + up * half], False, 0.6))
            wafer.decals.append(("black", [face_c + up * off - h * half, face_c + up * off + h * half], False, 0.6))
    cam = _Camera(eye=(40.0, -420.0, 380.0), target=(10.0, 10.0, 30.0))
    cam.fit([p for s in solids for p in s.v], (ART_FRAME[0] - 4, ART_FRAME[1] - 4))

    # Three rays: laser -> mirror -> wafer, side by side across the line of sight (where they
    # meet the mirror is hidden behind it), each a chain of short pieces, so each piece is hidden
    # or not on its own. Where they land on the wafer, its dies light up.
    hit = np.array([*mirror_at, beam_z]) + np.array([*mn, 0]) * 2.7  # on the mask (the rays go through its holes)
    for k in (-1, 0, 1):
        ends = []
        for a, b in ((aperture, hit), (hit, face_c)):
            side = np.cross(b - a, cam.f)
            side = side / np.linalg.norm(side) * k * RAY_SPACING
            ends.append((a + side, b + side))
        (a1, b1), (a2, b2) = ends
        n_m = np.array([*mn, 0.0])  # keep the ends on the mask's and the wafer's faces (not inside them)
        b1 = b1 - n_m * np.dot(b1 - hit, n_m)
        a2 = a2 - n_m * np.dot(a2 - hit, n_m)
        b2 = b2 - n * np.dot(b2 - face_c, n)
        for a, b in ((a1, b1), (a2, b2)):
            pts = [a + (b - a) * i / 16 for i in range(17)]
            for p, q in zip(pts, pts[1:]):
                solids.append(_Flat([p, q], "purple", _stroke(cam(p), cam(q), RAY)))
        # The die it lands on (die centres are at multiples of the pitch from the face's centre).
        du, dv = np.dot(b2 - face_c, h), np.dot(b2 - face_c, up)
        cc = face_c + h * pitch * round(du / pitch) + up * pitch * round(dv / pitch)
        wafer.decals.append(("purple", [cc + 2.6 * (h * math.cos(t) + up * math.sin(t))
                                        for t in np.linspace(0, 2 * math.pi, 16, endpoint=False)], True, 0))

    # A sparkle where the rays leave the laser.
    ax, ay = cam(aperture)
    star = []
    for i in range(8):
        r = 7.0 if i % 2 == 0 else 1.7
        a = math.radians(45 * i)
        star.append((ax + r * math.cos(a), ay + r * math.sin(a)))
    return _render(solids, cam, extras_front=[("purple", [_poly(star)])])


def lid_art(name: str, width: float, depth: float) -> dict:
    """{colour name: solid} for the artwork, as printed: on the XY plane from z = 0 to ART_DEPTH,
    mirrored (the lid lies top down), centred on the origin; {} for no artwork."""
    if not name:
        return {}
    if name not in ARTS:
        raise ValueError(f"Unknown lid artwork {name!r}.")
    scale = art_scale(width, depth)
    covered = None
    faces: dict[str, Sketch] = {}
    for colour, shapes in _euv():
        region = _union([x for x in shapes if x is not None])
        if region is None or _area(region) <= 0:
            continue
        if covered is not None:
            region = region - covered
        covered = region if covered is None else covered + region
        if colour is not None and region.area > 0:
            faces[colour] = region if colour not in faces else faces[colour] + region
    out = {}
    for colour, face in faces.items():
        solid = extrude(face.scale(scale) if scale != 1 else face, amount=ART_DEPTH)
        if solid.bounding_box().min.Z < -1e-6:  # a face pointing down extrudes down: flip it
            solid = Pos(0, 0, ART_DEPTH) * solid
        out[colour] = mirror(solid, about=Plane.XZ)
    return out
