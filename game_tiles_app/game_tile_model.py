"""
    Multicolour game tiles: a tile whose top face shows a pattern in relief (earth, water,
    bricks, a door, a button, ...) in several colours, for multimaterial printing.

    Each colour is a separate body (named after the colour), so a slicer can assign one
    filament to each. The base body is the whole tile; the other colours are set `inlay_depth`
    into its top face and most stand out above it, some with sloping sides (stones, waves,
    rocks); grass blades, flames and the upright door are upright plates; mortar joints, seams,
    cracks and the pit are sunk. Asphalt (a road) stays flat. The tile is printed as shown:
    flat on its bottom face, pattern up, without supports. Its thickness has no upper limit,
    so it can also be a block or cube.

    Shapes: square (side = size), rectangle (size x length), hexagon (flat sides top and
    bottom, size across the flats), triangle (equilateral, side = size, pointing up) and
    circle (diameter = size). The pattern is drawn over the tile's bounding box and clipped to
    the outline; regular patterns (sand ripples, road markings, bricks, the checkerboard) repeat
    across square and rectangular tiles laid side by side. Random details (stones, drops,
    flames, ...) depend on `seed`; with several tiles each one gets its own variation.

    The connector is no tile but a sleeve of the tile's shape, to join two tiles rigidly (one
    on top of a part of the same shape): a thin wall with a stop inside halfway up, so each
    tile goes in CONNECTOR_SOCKET deep from either side. The stop is a flat triangle across
    every inside corner, whose open edge the printer bridges. Bulges on the inside of the
    walls clamp the tiles. Thickness and colour depth don't apply to it.

    Can also be run standalone:  python game_tile_model.py --type bricks --shape hexagon --out tile.step
"""

from __future__ import annotations

import argparse
import logging
import math
import random
from dataclasses import dataclass, field, replace
from typing import Callable

from cad_common.mesh_export import tessellate
from cad_common.text import printable_text

import numpy as np
from build123d import (
    Align, Axis, Box, Circle, Color, Compound, Cylinder, Kind, Location, Part, Plane, Polygon, Pos, Rectangle, Rot, Sketch, export_step, extrude, mirror,
    RectangleRounded, chamfer, fillet, loft, offset, revolve,
)

log = logging.getLogger("cad_generators.game_tiles")

GRID_SPACING = 3.0  # mm between tiles in the print file
MAX_COUNT = 36
SHAPES = ("square", "rectangle", "hexagon", "triangle", "circle")
MIN_LINE = 1.0  # mm; narrowest stripe, crack or gap, so it prints with a 0.4 mm nozzle


@dataclass
class TileParams:
    tile_type: str = "earth"
    shape: str = "square"
    size: float = 40.0  # side (square, triangle), width (rectangle), across flats (hexagon), diameter (circle)
    length: float = 60.0  # rectangle only: its length along y
    thickness: float = 4.0
    inlay_depth: float = 0.6  # depth of the coloured inlays in the top face
    count: int = 1
    seed: int = 1
    wall: float = 1.2  # connectors only: wall thickness
    clearance: float = 0.1  # connectors only: gap between tile and wall on every side
    base_colour: str = "white"  # the bottom of the tile, below everything visible on top; "" = the tile's own base colour
    # The rough, hilly top in the printed mesh (3MF, preview; not the STEP file). Negative: the
    # type's own value (ROUGHNESS, HILLS); a depth or hill height of 0 leaves it smooth or flat.
    rough_depth: float = -1.0  # mm, how far the surface goes up and down
    rough_size: float = -1.0  # mm, the size of the bumps (wavelength)
    hill_height: float = -1.0  # mm, how far the gentle hills go up and down
    mirror_rib: float = 0.32  # mirror holder only: how far its crush ribs stand out of the slot's walls (0: none, glue the disc)
    mirror_handle: float = 40.0  # mirror holder only: the top of the handle behind the disc above the tile's top (0: no handle)
    mirror_colour: str = "blue"  # mirror holder only: colour of the handle's top (MIRROR_CAP), to tell mirrors apart
    mask_count: int = 3  # mask holder only: example masks (random patterns) printed beside the tile
    cell_rib: float = 0.1  # laser holder only: how far the cell plug's crush ribs press into the slot's ends (interference)
    cell_rib_width: float = 1.0  # laser holder only: the ribs' width (across the plug)
    cover_gap: float = 0.5  # laser holder only: the cover's gap above the cradle, closed by the screws (clamping the module)
    keycap_clearance: float = 0.3  # laser holder only: the keycap's stem this much smaller than the switch's 7.6 x 5.8 mm opening
    mask_thickness: float = 0.5  # mask holder only: the masks' thickness (the slot follows it)
    mask_columns: int = 5  # mask holder only: the masks' grid of holes, columns across
    mask_rows: int = 4  # mask holder only: and rows up
    mask_bar: float = 0.7  # mask holder only: the bars between the holes
    mask_clearance: float = 0.2  # mask holder only: play between the mask and the rim, so it slides in and out
    mirror_colour2: str = "green"  # mirror and mask holder: the colour of the band below the handle's top (with mirror_colour, a code)
    mask_fill: float = 0.3  # mask holder only: the chance that a cell of an example mask is left solid (no hole)
    tag_cubes: bool = False  # laser demo set only: each holder on an AprilTag cube (LASER_SET_TAGS) instead of a flat tile
    tag_id: int = -1  # a holder on an AprilTag cube (the tile's size; thickness = size + stop + tile, see set_members) with this tag16h5 id; -1: a flat tile


# Colour names (also the body names in the 3MF and STEP files) and their preview colours.
PALETTE = {
    "brown": (0.45, 0.29, 0.15), "dark_brown": (0.26, 0.16, 0.08), "grey": (0.55, 0.55, 0.55),
    "light_grey": (0.78, 0.78, 0.76), "dark_grey": (0.28, 0.28, 0.3), "black": (0.06, 0.06, 0.06),
    "white": (0.95, 0.95, 0.95), "sand": (0.93, 0.82, 0.55), "tan": (0.76, 0.6, 0.34),
    "asphalt": (0.2, 0.2, 0.22), "blue": (0.1, 0.35, 0.75), "light_blue": (0.45, 0.75, 0.98),
    "slate": (0.3, 0.35, 0.45), "dark_red": (0.55, 0.06, 0.03), "red": (0.85, 0.1, 0.08),
    "orange": (1.0, 0.5, 0.05), "yellow": (1.0, 0.85, 0.1), "brick": (0.7, 0.25, 0.15),
    "dark_brick": (0.5, 0.17, 0.1), "steel": (0.78, 0.8, 0.83), "wood": (0.78, 0.56, 0.32),
    "dark_wood": (0.42, 0.26, 0.12), "gold": (0.95, 0.72, 0.15), "green": (0.28, 0.62, 0.2),
    "dark_green": (0.12, 0.38, 0.1), "ice": (0.62, 0.84, 0.95), "dark_rock": (0.17, 0.12, 0.1),
    "violet": (0.62, 0.32, 0.92), "dark_purple": (0.2, 0.06, 0.3),
}


# --- 2D helpers (all in mm, tile centred on the origin) ---

def _sk(shape) -> Sketch:
    """A Sketch of the faces of `shape`, always wrapped in a compound: booleans on a Sketch
    holding a bare face silently return nothing."""
    return Sketch(Compound(shape.faces()).wrapped)


def _poly(points) -> Sketch:
    """Polygon face, made counterclockwise: a clockwise one would face down and extrude downwards."""
    pts = np.asarray(points, dtype=float)
    if np.sum(pts[:, 0] * np.roll(pts[:, 1], -1) - np.roll(pts[:, 0], -1) * pts[:, 1]) < 0:
        pts = pts[::-1]
    return _sk(Polygon(*[(float(x), float(y)) for x, y in pts], align=None))


def _circle(x: float, y: float, r: float, n: int = 0) -> Sketch:
    n = n or max(12, int(2 * math.pi * r / 0.5))
    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    return _poly(np.column_stack([x + r * np.cos(a), y + r * np.sin(a)]))


def _union(sketches: list) -> Sketch | None:
    sketches = [s for s in sketches if s is not None and s.faces()]
    if not sketches:
        return None
    if len(sketches) == 1:
        return sketches[0]
    return _sk(sketches[0].fuse(*sketches[1:]).clean())


def _rotate(points: np.ndarray, angle_deg: float) -> np.ndarray:
    a = math.radians(angle_deg)
    rot = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    return points @ rot.T


def _blob(x, y, r, rng, n: int = 9, jitter: float = 0.3) -> Sketch:
    """Irregular rounded lump of about radius r."""
    a = np.linspace(0, 2 * math.pi, n, endpoint=False) + rng.uniform(0, 2 * math.pi)
    radii = r * (1 + jitter * (np.array([rng.random() for _ in range(n)]) * 2 - 1))
    return _poly(np.column_stack([x + radii * np.cos(a), y + radii * np.sin(a)]))


def _stroke(points: np.ndarray, width) -> Sketch:
    """Band of `width` (a number or one per point) along a smooth curve."""
    points = np.asarray(points, dtype=float)
    width = np.broadcast_to(np.asarray(width, dtype=float), (len(points),))
    tangent = np.gradient(points, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    normal = np.column_stack([-tangent[:, 1], tangent[:, 0]]) * (width / 2)[:, None]
    return _poly(np.vstack([points + normal, (points - normal)[::-1]]))


def _polyline(points, width: float) -> Sketch | None:
    """Band of `width` along a polyline with corners (round joints)."""
    parts = []
    for (x0, y0), (x1, y1) in zip(points[:-1], points[1:]):
        length, angle = math.hypot(x1 - x0, y1 - y0), math.degrees(math.atan2(y1 - y0, x1 - x0))
        rect = np.array([[0, -width / 2], [length, -width / 2], [length, width / 2], [0, width / 2]])
        parts.append(_poly(_rotate(rect, angle) + (x0, y0)))
    parts += [_circle(x, y, width / 2, 12) for x, y in points[1:-1]]
    return _union(parts)


def _teardrop(x, y, r, length, angle_deg) -> np.ndarray:
    """Outline of a drop: round end of radius r at (x, y), point `length` away at angle_deg."""
    beta = math.acos(min(r / length, 0.99))
    phi = np.linspace(math.pi / 2 + beta, 2.5 * math.pi - beta, 24)
    pts = np.vstack([[0, length], np.column_stack([r * np.cos(phi), r * np.sin(phi)])])
    return _rotate(pts, angle_deg - 90) + (x, y)


def _star(x, y, r_out, r_in, points: int = 5, angle_deg: float = 90) -> Sketch:
    a = np.radians(angle_deg) + np.arange(2 * points) * math.pi / points
    r = np.where(np.arange(2 * points) % 2 == 0, r_out, r_in)
    return _poly(np.column_stack([x + r * np.cos(a), y + r * np.sin(a)]))


def _clip_convex(poly: np.ndarray, normal: np.ndarray, limit: float) -> np.ndarray:
    """Part of a convex polygon where normal . p <= limit (Sutherland-Hodgman)."""
    out = []
    for i in range(len(poly)):
        p, q = poly[i], poly[(i + 1) % len(poly)]
        dp, dq = normal @ p - limit, normal @ q - limit
        if dp <= 0:
            out.append(p)
        if dp * dq < 0:
            out.append(p + (q - p) * dp / (dp - dq))
    return np.array(out) if len(out) >= 3 else np.zeros((0, 2))


def _voronoi_cells(seeds: np.ndarray, gap: float, bound: float) -> list[np.ndarray]:
    """Voronoi cell of every seed, shrunk so neighbouring cells are `gap` apart."""
    cells = []
    square = np.array([[-bound, -bound], [bound, -bound], [bound, bound], [-bound, bound]], dtype=float)
    for i, s in enumerate(seeds):
        cell = square
        for j, t in enumerate(seeds):
            d = t - s
            dist = np.linalg.norm(d)
            if j == i or dist == 0:
                continue
            u = d / dist
            cell = _clip_convex(cell, u, u @ (s + t) / 2 - gap / 2)
            if len(cell) == 0:
                break
        if len(cell):
            cells.append(cell)
    return cells


# --- Tile outline ---

def outline_points(p: TileParams) -> np.ndarray:
    """Outline of the tile (counterclockwise), centred on its bounding box."""
    s = p.size
    if p.shape == "square":
        return np.array([[-s / 2, -s / 2], [s / 2, -s / 2], [s / 2, s / 2], [-s / 2, s / 2]])
    if p.shape == "rectangle":
        w, h = s, p.length
        return np.array([[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]])
    if p.shape == "hexagon":
        r = s / math.sqrt(3)  # corner radius for `size` across the flats
        a = np.radians(np.arange(6) * 60)
        return np.column_stack([r * np.cos(a), r * np.sin(a)])
    if p.shape == "triangle":
        h = s * math.sqrt(3) / 2
        return np.array([[-s / 2, -h / 2], [s / 2, -h / 2], [0, h / 2]])
    a = np.linspace(0, 2 * math.pi, 128, endpoint=False)
    return np.column_stack([s / 2 * np.cos(a), s / 2 * np.sin(a)])


class Ctx:
    """What a pattern needs to know about the tile: its size, outline and random generator."""

    def __init__(self, p: TileParams, seed: int, assembled: bool = False):
        self.p = p
        self.assembled = assembled  # loose parts in place, with bought parts (the laser holder's preview)
        pts = outline_points(p)
        self.outline = _poly(pts)
        self.w, self.h = float(np.ptp(pts[:, 0])), float(np.ptp(pts[:, 1]))
        self.s = min(self.w, self.h)
        self.k = self.s / 40.0  # pattern scale: details are drawn for a 40 mm tile
        self.area = self.outline.area
        self.rng = random.Random(seed)
        # Centre and radius of the largest circle inside the tile, for centred emblems
        # (on a triangle that is lower than the middle of its bounding box).
        self.cy = -self.h / 6 if p.shape == "triangle" else 0.0
        self.inr = self.s / (2 * math.sqrt(3)) if p.shape == "triangle" else self.s / 2
        # Half-planes of the (convex) outline, for "is this circle inside" tests.
        nxt = np.roll(pts, -1, axis=0)
        edge = nxt - pts
        self._normals = np.column_stack([edge[:, 1], -edge[:, 0]]) / np.linalg.norm(edge, axis=1)[:, None]
        self._limits = np.einsum("ij,ij->i", self._normals, pts)

    def hgt(self, height: float) -> float:
        """A relief height for a 40 mm tile, scaled with the tile (at least 0.4 mm)."""
        return max(0.4, height * self.k)

    def line(self, width: float) -> float:
        """A line width scaled with the tile, but never narrower than MIN_LINE."""
        return max(MIN_LINE, width * self.k)

    def inside(self, x: float, y: float, r: float = 0.0) -> bool:
        return bool(np.all(self._normals @ np.array([x, y]) - self._limits <= -r))

    def scatter(self, count: int, rmin: float, rmax: float, gap: float = 0.5, margin: float = 0.3, avoid=()):
        """Up to `count` random circles (x, y, r) inside the tile that keep `gap` apart."""
        placed = list(avoid)
        out = []
        for _ in range(count * 30):
            if len(out) >= count:
                break
            r = self.rng.uniform(rmin, rmax)
            x, y = self.rng.uniform(-self.w / 2, self.w / 2), self.rng.uniform(-self.h / 2, self.h / 2)
            if not self.inside(x, y, r + margin):
                continue
            if any(math.hypot(x - a, y - b) < r + c + gap for a, b, c in placed):
                continue
            placed.append((x, y, r))
            out.append((x, y, r))
        return out

    def grid(self, pitch_x: float, pitch_y: float, stagger: bool = False, jitter: float = 0.0):
        """Points of a grid covering the tile (every other row shifted half a pitch if stagger)."""
        nx, ny = int(self.w / pitch_x) + 2, int(self.h / pitch_y) + 2
        for j in range(-ny, ny + 1):
            for i in range(-nx, nx + 1):
                x = (i + (0.5 if stagger and j % 2 else 0)) * pitch_x
                y = j * pitch_y
                if jitter:
                    x += self.rng.uniform(-jitter, jitter)
                    y += self.rng.uniform(-jitter, jitter)
                yield x, y


@dataclass
class Layer:
    """One coloured region of the top face.

    height: 0 = inlay flush with the top, > 0 raised that far above it (with sloping sides
    when `taper` > 0, in degrees), < 0 sunk that far below it. A layer with the base colour
    sinks or raises the base itself (a groove, raised cobbles). `solids` are extra 3D shapes in
    that colour standing on the top face (z = 0 there), e.g. spikes, grass blades, flames.
    Each layer is a body of its own (one kind of part, e.g. all the drops), also when another
    layer has its colour, so its colour can be changed alone in the slicer; layers with the same
    `name` (and colour) share one body. A layer in the base colour is part of the base, unless
    `apart`.
    """
    color: str
    region: Sketch | None
    height: float = 0.0
    solids: list = field(default_factory=list)
    taper: float = 0.0
    name: str = ""  # what it is, e.g. "handle": "blue (handle)" when another body is blue too
    apart: bool = False  # in the base colour: still a body of its own, not part of the base


@dataclass
class Design:
    base: str  # colour of the tile body
    layers: list[Layer]  # in drawing order: later layers cover earlier ones
    # Separate parts printed beside the tile, (colour, solid[, name]) with the bed at z = 0 (e.g.
    # a cover); parts with the same colour and name share a body.
    loose: list = field(default_factory=list)
    # Inlays in the tile's side walls, (colour, solid[, name]) with the tile's bottom at z = 0
    # (e.g. the mirror holder's red and green dots): cut out of the base and the bottom body.
    edge: list = field(default_factory=list)


def _fin(profile, thickness: float, angle_deg: float, x: float, y: float) -> Part:
    """Upright plate: `profile` (u, z) points in a vertical plane, `thickness` thick, turned
    angle_deg about the z axis and standing at (x, y)."""
    face = Plane.XZ * Polygon(*[(float(u), float(z)) for u, z in profile], align=None)
    plate = extrude(face, amount=thickness / 2, both=True)
    return Pos(x, y, 0) * Rot(0, 0, angle_deg) * plate


def _fuse(parts: list) -> Part:
    return Part(parts[0].fuse(*parts[1:]).clean().wrapped) if len(parts) > 1 else parts[0]


def _rect(x0, y0, x1, y1) -> Sketch:
    return _poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def _crack(c: Ctx, x: float, y: float, angle: float, steps: int, step: float, width: float = MIN_LINE,
           branch: float = 0.25, spread: float = 40) -> list[Sketch]:
    """A random crack: a wandering polyline from (x, y), with short side branches."""
    pts, out = [(x, y)], []
    for _ in range(steps):
        angle += c.rng.uniform(-spread, spread)
        s = c.rng.uniform(0.7, 1.3) * step
        x, y = x + s * math.cos(math.radians(angle)), y + s * math.sin(math.radians(angle))
        pts.append((x, y))
        if c.rng.random() < branch:
            b = math.radians(angle + c.rng.choice((-1, 1)) * c.rng.uniform(40, 70))
            length = c.rng.uniform(0.5, 1.0) * step
            out.append(_polyline([(x, y), (x + length * math.cos(b), y + length * math.sin(b))], width))
    out.append(_polyline(pts, width))
    return [s for s in out if s is not None]


def _arc(x: float, y: float, r: float, width: float, a0: float, a1: float) -> Sketch:
    """Band of `width` along a circular arc from a0 to a1 degrees (less than a full turn)."""
    a = np.radians(np.linspace(a0, a1, max(8, int(abs(a1 - a0) / 8))))
    return _stroke(np.column_stack([x + r * np.cos(a), y + r * np.sin(a)]), width)


def _shell(x: float, y: float, r: float, heading: float) -> tuple[Sketch, list[Sketch]]:
    """A scallop shell: fan with a wavy edge and two small ears at the hinge, plus its ribs."""
    t = np.radians(np.linspace(-70, 70, 40))
    rr = r * (1 + 0.06 * np.cos(9 * t))
    edge = np.column_stack([rr * np.cos(t), rr * np.sin(t)])
    ears = np.array([[0.05 * r, -0.35 * r], [-0.15 * r, -0.3 * r], [-0.15 * r, 0.3 * r], [0.05 * r, 0.35 * r]])
    outline = np.vstack([edge, ears[3:], ears[2:3], ears[1:2], ears[0:1]])
    shell = _poly(_rotate(outline, heading) + (x, y))
    ribs = [_polyline(_rotate(np.array([[0.25 * r, 0.0], [0.85 * r * math.cos(a), 0.85 * r * math.sin(a)]]), heading) + (x, y), 0.7)
            for a in np.radians([-40, 0, 40])]
    return shell, ribs


def _bird_tracks(c: Ctx, count: int) -> list[Sketch]:
    """A short trail of three-toed footprints."""
    x, y = c.rng.uniform(-0.3, 0.3) * c.w, c.rng.uniform(-0.3, 0.3) * c.h
    heading = c.rng.uniform(0, 360)
    toe = 1.5 * max(1, c.k)
    prints = []
    for i in range(count):
        heading += c.rng.uniform(-15, 15)
        hr = math.radians(heading)
        side = 1.2 * max(1, c.k) * (1 if i % 2 else -1)
        px, py = x + side * -math.sin(hr), y + side * math.cos(hr)
        if c.inside(px, py, 2.5 * toe):
            for d in (-35, 0, 35):
                a = math.radians(heading + d)
                prints.append(_polyline([(px, py), (px + toe * math.cos(a), py + toe * math.sin(a))], MIN_LINE))
        x, y = x + 3.2 * max(1, c.k) * math.cos(hr), y + 3.2 * max(1, c.k) * math.sin(hr)
    return prints


# --- Patterns: one function per tile type ---

def _earth(c: Ctx) -> Design:
    """Soil with dark clods, stones, small pebbles and dry cracks."""
    clod_xy = c.scatter(int(c.area / 80), 1.3 * c.k, 3.2 * c.k, 0.8)
    stone_xy = c.scatter(int(c.area / 220), 0.8 * c.k, 1.6 * c.k, 0.8, avoid=clod_xy)
    pebble_xy = c.scatter(int(c.area / 45), 0.45, 0.75 * max(1, c.k), 0.5, avoid=clod_xy + stone_xy)
    clods = [_blob(x, y, r, c.rng) for x, y, r in clod_xy]
    stones = [_blob(x, y, r, c.rng, 7, 0.2) for x, y, r in stone_xy]
    pebbles = [_blob(x, y, r, c.rng, 6, 0.15) for x, y, r in pebble_xy]
    cracks = []
    for x, y, _ in c.scatter(max(1, int(c.area / 700)), 1.0, 1.0, 8 * c.k):
        cracks += _crack(c, x, y, c.rng.uniform(0, 360), c.rng.randint(3, 5), 2.5 * c.k)
    return Design("brown", [Layer("dark_brown", _union(cracks), height=-c.hgt(0.4), name="cracks"),
                            Layer("dark_brown", _union(clods), c.hgt(1.0), taper=25, name="clods"),
                            Layer("grey", _union(stones), c.hgt(1.5), taper=20, name="stones"),
                            Layer("grey", _union(pebbles), c.hgt(0.6), taper=30, name="stones")])


def _sand(c: Ctx) -> Design:
    """Wind ripples with pebbles, a few shells, crab holes with little mounds and bird tracks."""
    pitch = c.h / max(1, round(c.h / (6.5 * c.k)))  # whole number of ripples, so tiles join up
    wavelength = c.w / max(1, round(c.w / (16 * c.k)))
    x = np.linspace(-c.w / 2 - 2, c.w / 2 + 2, 80)
    ripples = []
    for j, y0 in enumerate(np.arange(-c.h / 2, c.h / 2 + pitch, pitch)):
        y = y0 + 1.4 * c.k * np.sin(2 * math.pi * x / wavelength + j * 1.3)
        ripples.append(_stroke(np.column_stack([x, y]), c.line(1.2)))
    shell_xy = c.scatter(max(1, int(c.area / 700)), 2.6 * c.k, 3.2 * c.k, 2.0)
    hole_xy = c.scatter(max(2, int(c.area / 450)), 1.5 * c.k, 1.5 * c.k, 2.0, avoid=shell_xy)
    dots = [_circle(x, y, r) for x, y, r in c.scatter(int(c.area / 140), 0.6, 0.9 * max(1, c.k), 1.0, avoid=shell_xy + hole_xy)]
    shells, ribs = [], []
    for x, y, r in shell_xy:
        s, rb = _shell(x, y, r, c.rng.uniform(0, 360))
        shells.append(s)
        ribs += rb
    hole_r = max(0.6, 0.6 * c.k)
    mounds = [_sk(_circle(x, y, 1.5 * c.k) - _circle(x, y, hole_r)) for x, y, _ in hole_xy]
    holes = [_circle(x, y, hole_r) for x, y, _ in hole_xy]
    return Design("sand", [Layer("tan", _union(ripples), c.hgt(0.6), name="ripples"),
                           Layer("tan", _union(_bird_tracks(c, 6)), height=-c.hgt(0.3), name="bird tracks"),
                           Layer("tan", _union(dots), c.hgt(0.5), taper=30, name="dots"),
                           Layer("tan", _union(mounds), c.hgt(0.5), taper=30, name="mounds"),
                           Layer("sand", _union(holes), height=-c.hgt(0.8)),
                           Layer("white", _union(shells), c.hgt(0.9), taper=15, name="shells"),
                           Layer("white", _union(ribs), c.hgt(0.5), name="shells")])


def _asphalt(c: Ctx) -> Design:
    """A flat road: a dashed centre line and solid edge lines."""
    width = max(1.2, 0.05 * c.s)
    dash = c.h / 4  # dashes of a quarter tile with equal gaps, centred on y = 0: they continue on the next tile
    line = [_rect(-width / 2, y - dash / 2, width / 2, y + dash / 2) for y in (-c.h / 2, 0, c.h / 2)]
    edge_x = c.w / 2 - 3 * c.k
    edges = [_rect(sx * edge_x - width / 2, -c.h, sx * edge_x + width / 2, c.h) for sx in (-1, 1)]
    return Design("asphalt", [Layer("white", _union(line + edges), name="road lines")])  # a flat road


def _wave(x, y, length, amplitude, width) -> Sketch:
    t = np.linspace(0, 1, 30)
    pts = np.column_stack([x + (t - 0.5) * length, y + amplitude * np.sin(2 * math.pi * t)])
    return _stroke(pts, np.maximum(0.6, width * np.sin(math.pi * t) ** 0.5))


def _water(c: Ctx) -> Design:
    """Waves with foam, ripple rings and a few lily pads (one with a flower)."""
    length, pitch_y = 11 * c.k, 6.5 * c.k
    pad_xy = c.scatter(max(1, int(c.area / 900)), 3.6 * c.k, 4.6 * c.k, 2.0)
    waves, foam = [], []
    for x, y in c.grid(length * 1.3, pitch_y, stagger=True, jitter=0.8 * c.k):
        if c.inside(x, y, 1.5 * c.k):  # waves may run off the edge (clipped)
            waves.append(_wave(x, y, length, 1.1 * c.k, c.line(1.5)))
            if c.rng.random() < 0.35 and c.inside(x + length * 0.28, y + 2.2 * c.k, 1.5):
                foam.append(_circle(x + length * 0.28, y + 2.2 * c.k, max(0.6, 0.7 * c.k)))
    rings = []
    for x, y, _ in c.scatter(max(1, int(c.area / 1000)), 5 * c.k, 5 * c.k, 1.0, avoid=pad_xy):
        for rr in (2.2 * c.k, 4.0 * c.k):
            a0 = c.rng.uniform(0, 360)
            rings += [_arc(x, y, rr, MIN_LINE, a0, a0 + 130), _arc(x, y, rr, MIN_LINE, a0 + 170, a0 + 320)]
    pads, veins, petals = [], [], []
    for i, (x, y, r) in enumerate(pad_xy):
        notch = c.rng.uniform(0, 360)
        pad = _sk(_circle(x, y, r) - _poly(_rotate(np.array([[0, 0], [1.3 * r, -0.35 * r], [1.3 * r, 0.35 * r]]), notch) + (x, y)))
        pads.append(pad)
        veins += [_polyline([(x, y), (x + 0.8 * r * math.cos(math.radians(a)), y + 0.8 * r * math.sin(math.radians(a)))], 0.8)
                  for a in notch + np.array([60, 120, 180, 240, 300])]
        if i == 0:
            pr = max(0.8, 0.9 * c.k)
            petals += [_circle(x - 0.3 * r + 1.1 * pr * math.cos(a), y + 1.1 * pr * math.sin(a), pr) for a in np.radians(np.arange(6) * 60)]
    return Design("blue", [Layer("light_blue", _union(waves), c.hgt(0.8), taper=15, name="waves"),
                           Layer("light_blue", _union(rings), c.hgt(0.5), name="ripples"),
                           Layer("white", _union(foam), c.hgt(1.0), taper=25, name="foam"),
                           Layer("green", _union(pads), c.hgt(1.0), taper=15, name="lily pads"),
                           Layer("green", _union(veins), c.hgt(0.6), name="lily pads"),
                           Layer("white", _union(petals), c.hgt(1.8), taper=20, name="flowers")])


def _rain(c: Ctx) -> Design:
    """Drops and streaks, puddles with splash rings."""
    pitch = 8 * c.k
    puddle_xy = c.scatter(max(1, int(c.area / 900)), 4.0 * c.k, 5.5 * c.k, 3.0)
    drops, streaks = [], []
    for x, y in c.grid(pitch, pitch, stagger=True, jitter=1.2 * c.k):
        if c.inside(x, y, 3.2 * c.k) and all(math.hypot(x - a, y - b) > r + 3 * c.k for a, b, r in puddle_xy):
            drops.append(_poly(_teardrop(x, y, 1.3 * c.k, 3.4 * c.k, 110)))
        xs, ys = x + pitch / 2, y + pitch / 4
        if c.rng.random() < 0.6 and c.inside(xs, ys, 2.6 * c.k):
            d = _rotate(np.array([[0.0, -2.2 * c.k], [0.0, 2.2 * c.k]]), 20) + (xs, ys)
            streaks.append(_polyline(d, MIN_LINE))
    puddles = [_blob(x, y, r, c.rng, 12, 0.15) for x, y, r in puddle_xy]
    rings = []
    for x, y, r in puddle_xy:
        for rr in (0.35 * r, 0.7 * r):
            a0 = c.rng.uniform(0, 360)
            rings += [_arc(x, y, rr, MIN_LINE, a0, a0 + 150), _arc(x, y, rr, MIN_LINE, a0 + 190, a0 + 330)]
    sunk = c.hgt(0.6)
    return Design("slate", [Layer("slate", _union(puddles), height=-sunk),
                            Layer("light_blue", _union(rings), height=-sunk + 0.3, name="ripples"),
                            Layer("white", _union(streaks), c.hgt(0.6), name="rain"),
                            Layer("light_blue", _union(drops), c.hgt(1.2), taper=15, name="drops")])


def _flame_profile(r: float, bend: float) -> np.ndarray:
    """Side view of a flame standing on z = 0: the upper part of a drop, bent sideways towards
    the tip, flat at the bottom."""
    pts = _teardrop(0, 0, r, 2.8 * r, 90)  # tip first, then down the left side and up the right
    tip, rest = pts[:1], pts[1:]
    upper = rest[rest[:, 1] > 0.02 * r]
    left, right = upper[upper[:, 0] < 0], upper[upper[:, 0] >= 0]
    out = np.vstack([tip, left, [[-r, 0.0], [r, 0.0]], right])
    out[:, 0] += bend * r * 0.6 * np.clip(out[:, 1] / (2.8 * r), 0, 1) ** 2
    return out


def _fire(c: Ctx) -> Design:
    """Flames as crossed upright plates (orange outside, a smaller yellow core crossing them),
    charcoal chunks around their feet and glowing embers."""
    pads, oranges, yellows = [], [], []
    thick = max(1.2, 1.6 * c.k)
    flame_xy = c.scatter(max(1, int(c.area / 260)), 3.0 * c.k, 4.4 * c.k, 1.5 * c.k)
    for x, y, r in flame_xy:
        a0 = c.rng.uniform(0, 90)
        outer = [_fin(_flame_profile(r, c.rng.uniform(-1, 1)), thick, a0 + 90 * i, x, y) for i in range(2)]
        inner = [_fin(_flame_profile(0.62 * r, c.rng.uniform(-0.6, 0.6)), thick * 2.2, a0 + 45 + 90 * i, x, y) for i in range(2)]
        core = _fuse(inner)
        oranges.append(Part((_fuse(outer) - core).wrapped))
        yellows.append(core)
        pads.append(_circle(x, y, r))
    coal = []
    for x, y, r in flame_xy:
        for _ in range(c.rng.randint(2, 3)):
            a = c.rng.uniform(0, 2 * math.pi)
            d = r + 1.6 * c.k
            cx, cy = x + d * math.cos(a), y + d * math.sin(a)
            if c.inside(cx, cy, 1.8 * c.k):
                coal.append(_blob(cx, cy, c.rng.uniform(1.0, 1.5) * c.k, c.rng, 6, 0.25))
    coal_xy = [(x, y, r + 2.5 * c.k) for x, y, r in flame_xy]
    embers = [_circle(x, y, r) for x, y, r in c.scatter(int(c.area / 160), 0.6, 0.9, 1.0, avoid=coal_xy)]
    return Design("dark_red", [Layer("dark_grey", _union(coal), c.hgt(1.0), taper=20),
                               Layer("orange", _union(pads), solids=oranges, name="flames"), Layer("yellow", None, solids=yellows),
                               Layer("orange", _union(embers), c.hgt(0.8), taper=30, name="embers")])


def _bricks(c: Ctx) -> Design:
    """Running bond with deep mortar joints; some bricks darker, some sticking out a little,
    some with chipped corners, and small pits in the surface."""
    rows = max(2, round(c.h / (8 * c.k)))
    row_h = c.h / rows
    per_row = max(1, round(c.w / (2 * row_h)))
    brick_w = c.w / per_row
    mortar = c.line(1.2)
    bricks, dark, proud, proud_dark = [], [], [], []
    for j in range(rows):
        y = -c.h / 2 + (j + 0.5) * row_h
        shift = brick_w / 2 if j % 2 else 0.0
        for i in range(-1, per_row + 1):
            x = -c.w / 2 + (i + 0.5) * brick_w + shift
            x0, y0 = x - brick_w / 2 + mortar / 2, y - row_h / 2 + mortar / 2
            x1, y1 = x + brick_w / 2 - mortar / 2, y + row_h / 2 - mortar / 2
            b = _rect(x0, y0, x1, y1)
            if c.rng.random() < 0.3:  # a chipped corner
                cx, cy = c.rng.choice([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
                chip = c.rng.uniform(1.5, 2.5) * c.k
                sx, sy = (1 if cx == x0 else -1), (1 if cy == y0 else -1)
                b = _sk(b - _poly([(cx, cy), (cx + sx * chip, cy), (cx, cy + sy * chip)]))
            is_dark = c.rng.random() < 0.25
            (dark if is_dark else bricks).append(b)
            if c.rng.random() < 0.2:
                (proud_dark if is_dark else proud).append(b)
    joints = _sk(c.outline - _union(bricks + dark))
    plain = _union(bricks)
    pits = [_circle(x, y, 0.45) for x, y, _ in c.scatter(int(c.area / 60), 0.5, 0.5, 0.8)]
    pits = _sk(_union(pits) & plain) if pits and plain is not None else None
    lift = c.hgt(0.4)
    return Design("brick", [Layer("brick", _union(proud), lift), Layer("dark_brick", _union(dark), name="dark bricks"),
                            Layer("dark_brick", _union(proud_dark), lift, name="dark bricks"),
                            Layer("brick", pits, height=-c.hgt(0.3)),
                            Layer("light_grey", joints, height=-c.hgt(1.2))])


def _spikes(c: Ctx) -> Design:
    """Steel spikes on plates, on a floor of diamond tread plate."""
    nx, ny = max(1, round(c.w / (10 * c.k))), max(1, round(c.h / (10 * c.k)))
    pitch = min(c.w / nx, c.h / ny)
    a = 0.68 * pitch  # base of each spike
    height = 1.4 * a  # tall and sharp: the tip is 0.2 mm wide
    taper = math.degrees(math.atan((a / 2 - 0.1) / height))
    plates, spikes = [], []
    for j in range(ny):
        for i in range(nx):
            x, y = -c.w / 2 + (i + 0.5) * c.w / nx, -c.h / 2 + (j + 0.5) * c.h / ny
            plate = a + 1.6
            if not all(c.inside(x + sx * plate / 2, y + sy * plate / 2, 0.5) for sx in (-1, 1) for sy in (-1, 1)):
                continue
            plates.append(_rect(x - plate / 2, y - plate / 2, x + plate / 2, y + plate / 2))
            spikes.append(Pos(x, y, 0) * extrude(Rectangle(a, a), amount=height, taper=taper))
    tread, step = [], 3.5 * c.k
    for j, y in enumerate(np.arange(-c.h / 2, c.h / 2 + step, step)):
        for i, x in enumerate(np.arange(-c.w / 2, c.w / 2 + step, step)):
            ang = 45 if (i + j) % 2 else -45
            seg = _rotate(np.array([[-1.1 * c.k, 0.0], [1.1 * c.k, 0.0]]), ang) + (x, y)
            tread.append(_polyline(seg, MIN_LINE))
    return Design("dark_grey", [Layer("dark_grey", _union(tread), c.hgt(0.4)),
                                Layer("steel", _union(plates), solids=spikes)])


def _door(c: Ctx) -> Design:
    """Door lying flat (a trapdoor): raised planks with grain and braces in a frame, black iron
    hinge straps with rivets, gold handle and keyhole."""
    frame = max(2.0, 3 * c.k)
    inner = _sk(offset(c.outline, -frame))
    planks, gap = 4, c.line(1.0)
    plank_w = (c.w - 2 * frame) / planks
    strips, grain = [], []
    for i in range(planks):
        x0 = -c.w / 2 + frame + i * plank_w
        strips.append(_rect(x0 + gap / 2, -c.h, x0 + plank_w - gap / 2, c.h))
        for _ in range(2):
            gx = x0 + c.rng.uniform(0.25, 0.75) * plank_w
            ys = np.linspace(-c.h / 2, c.h / 2, 40)
            xs = gx + 0.5 * c.k * np.sin(ys / (c.rng.uniform(5, 9) * c.k) + c.rng.uniform(0, 6))
            grain.append(_stroke(np.column_stack([xs, ys]), 0.8))
    brace_h = 0.1 * c.h
    brace_y = (-0.27 * c.h, 0.27 * c.h)
    braces = _union([_rect(-c.w, y - brace_h / 2, c.w, y + brace_h / 2) for y in brace_y])
    wood = _sk(_sk(inner & _union(strips)) - braces)
    seams = _sk(inner - _union(strips) - braces)
    plank_h, brace_top = c.hgt(0.6), c.hgt(1.4)
    r = 2.4 * c.k
    # The handle and keyhole halfway to the edge, where the tile is wide enough for them
    # (a triangle narrows towards the top).
    hx = min((c.w / 2 - frame) * 0.55, _half_width(c, -7.5 * c.k, r) - frame - r - 1.0)
    knob_h = max(1.5, 2.2 * c.k) + plank_h
    knob = Pos(hx, 0, 0) * revolve(Plane.XZ * Polygon((0, 0), (r, 0), (r, knob_h - 0.6), (r - 0.6, knob_h), (0, knob_h), align=None), Axis.Z)
    keyhole = _union([_circle(hx, -5 * c.k, max(0.8, 0.9 * c.k)),
                      _poly([(hx - 0.5 * max(1, c.k), -5 * c.k), (hx + 0.5 * max(1, c.k), -5 * c.k),
                             (hx + 0.8 * max(1, c.k), -7.5 * c.k), (hx - 0.8 * max(1, c.k), -7.5 * c.k)])])
    strap_x0, strap_x1 = -c.w / 2 + frame - 1.0, -c.w / 2 + frame + 0.45 * (c.w - 2 * frame)
    straps = _union([_rect(strap_x0, y - 0.3 * brace_h, strap_x1, y + 0.3 * brace_h) for y in brace_y])
    rivets = _union([_circle(x, y, max(0.6, 0.6 * c.k)) for y in brace_y
                     for x in np.linspace(strap_x0 + 2 * c.k, strap_x1 - 1.5 * c.k, 3)])
    return Design("dark_brown", [
        Layer("wood", wood, plank_h), Layer("dark_brown", _sk(wood & _union(grain)) if grain else None, plank_h - 0.3, name="grain"),
        Layer("dark_brown", seams, height=-0.6, name="seams"),
        Layer("dark_brown", _sk(inner & braces), brace_top, taper=20, name="braces"),
        Layer("black", straps, brace_top + 0.3, name="ironwork"), Layer("black", rivets, brace_top + 0.7, taper=30, name="ironwork"),
        Layer("black", keyhole, plank_h, name="keyhole"), Layer("gold", _circle(hx, 0, r), solids=[knob]),
    ])


def _arch(width: float, top: float, n: int = 24) -> list[tuple[float, float]]:
    """Outline (u, z) of a round-topped opening `width` wide, from z = 0 up to `top`."""
    r = width / 2
    a = np.linspace(0, math.pi, n)
    return [(r, 0.0)] + [(r * math.cos(t), top - r + r * math.sin(t)) for t in a] + [(-r, 0.0)]


def _half_width(c: Ctx, y0: float, y1: float) -> float:
    """Half the width of the tile over the whole band y0..y1 (the tile is symmetric in x)."""
    pts = outline_points(c.p)
    nxt = np.roll(pts, -1, axis=0)
    half = []
    for y in np.linspace(y0, y1, 5):
        xs = [x0 + (y - ya) * (x1 - x0) / (yb - ya) for (x0, ya), (x1, yb) in zip(pts, nxt) if (ya - y) * (yb - y) <= 0 and ya != yb]
        half.append(max(xs))
    return min(half)


def _door_upright(c: Ctx) -> Design:
    """A door standing upright in an arched frame as wide as the tile (so a game piece cannot
    walk around it), on a flagstone floor."""
    t_frame = max(4.0, 5 * c.k)
    t_leaf = 0.7 * t_frame
    w = 2 * _half_width(c, c.cy - t_frame / 2, c.cy + t_frame / 2)  # outer width of the frame
    fw = max(2.0, 2.6 * c.k)  # width of its posts and arch
    leaf_w = w - 2 * fw
    height = max(1.9 * c.inr, w / 2 + 0.6 * c.inr)  # top of the frame; the door has straight sides below the arch

    def slab(points, thickness):
        return extrude(Plane.XZ * Polygon(*points, align=None), amount=thickness / 2, both=True)

    leaf_outline = _arch(leaf_w, height - fw)
    frame = slab(_arch(w, height), t_frame) - slab(leaf_outline, t_frame + 1)
    leaf = slab(leaf_outline, t_leaf)
    groove = max(1.0, c.k)
    planks = max(3, round(leaf_w / (6 * max(1, c.k))))
    for i in range(1, planks):  # plank seams on both faces
        for side in (-1, 1):
            leaf = leaf - Pos(-leaf_w / 2 + i * leaf_w / planks, side * t_leaf / 2, height / 2) * Box(groove, 1.0, height)
    kx, kz = 0.3 * leaf_w, 0.42 * height
    kr = max(1.2, 1.5 * c.k)
    knob = Pos(kx, 0, kz) * Rot(90, 0, 0) * Cylinder(kr, t_leaf + 2 * kr)  # through the door: a knob on both sides
    hole_r = max(0.7, 0.7 * c.k)
    kz2 = kz - 3.5 * max(1, c.k)
    keyhole_outline = [(kx + hole_r * math.cos(a), kz2 + hole_r * math.sin(a)) for a in np.linspace(-0.3, math.pi + 0.3, 16)]
    keyhole_outline += [(kx - 0.9 * hole_r, kz2 - 2.6 * hole_r), (kx + 0.9 * hole_r, kz2 - 2.6 * hole_r)]
    keyhole = slab(keyhole_outline, t_leaf)  # flush with both faces
    leaf = leaf - knob - keyhole
    # Black iron hinge straps on both faces, from the hinge side two thirds across the door.
    strap_len, strap_h, strap_t = 0.62 * leaf_w, max(1.6, 2.0 * c.k), 0.6
    straps = [Pos(-leaf_w / 2 + strap_len / 2, side * (t_leaf / 2 + strap_t / 2 - 0.1), z) * Box(strap_len, strap_t + 0.2, strap_h)
              for z in (0.22 * height, 0.62 * height) for side in (-1, 1)]
    straps = _fuse(straps) - knob - leaf - frame  # on the faces, not in the wood
    shift = Pos(0, c.cy, 0)
    footprint = _rect(-w / 2, c.cy - t_frame / 2, w / 2, c.cy + t_frame / 2)
    pitch, joint = 10 * c.k, c.line(1.0)
    flags = [_rect(-c.w, y - joint / 2, c.w, y + joint / 2) for y in np.arange(-c.h, c.h, pitch)]
    for j, y in enumerate(np.arange(-c.h, c.h, pitch)):
        flags += [_rect(x - joint / 2, y, x + joint / 2, y + pitch) for x in np.arange(-c.w, c.w, pitch) + (pitch / 2 if j % 2 else 0)]
    return Design("grey", [
        Layer("grey", _union(flags), height=-0.6),
        Layer("dark_brown", footprint, solids=[shift * frame]),
        Layer("wood", None, solids=[shift * leaf]),
        Layer("gold", None, solids=[shift * knob]),
        Layer("black", None, solids=[shift * keyhole, shift * Part(straps.wrapped)]),
    ])


def _button(c: Ctx) -> Design:
    """Raised red push button in a yellow and black hazard ring, on a plate held by four screws."""
    r_btn, r_ring, y0 = 0.48 * c.inr, 0.72 * c.inr, c.cy
    ring = _sk(_circle(0, y0, r_ring) - _circle(0, y0, r_btn + 0.08 * c.inr))
    stripes = []
    pitch = 4 * c.k
    for x in np.arange(-r_ring * 2, r_ring * 2, pitch):
        pts = _rotate(np.array([[x, -2 * r_ring], [x + pitch / 2, -2 * r_ring], [x + pitch / 2, 2 * r_ring], [x, 2 * r_ring]]), 45) + (0, y0)
        stripes.append(_poly(pts))
    hazard = _sk(ring & _union(stripes))
    height = max(2.0, 3 * c.k)
    cham = min(1.0, height / 3)
    cap = revolve(Plane.XZ * Polygon((0, 0), (r_btn, 0), (r_btn, height - cham), (r_btn - cham, height), (0, height), align=None), Axis.Z)
    ring_h = c.hgt(0.6)
    screw_r = max(1.0, 1.3 * c.k)
    screws = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            # In the corners of a square tile; elsewhere on a circle around the button.
            x, y = sx * (c.w / 2 - 3.2 * c.k), y0 + sy * (c.h / 2 - 3.2 * c.k)
            if not c.inside(x, y, screw_r + 0.8) or math.hypot(x, y - y0) < r_ring + screw_r + 1:
                d = 0.86 * c.inr
                x, y = sx * d / math.sqrt(2), y0 + sy * d / math.sqrt(2)
            if c.inside(x, y, screw_r + 0.5):
                slot = _poly(_rotate(np.array([[-screw_r, -0.35], [screw_r, -0.35], [screw_r, 0.35], [-screw_r, 0.35]]),
                                     c.rng.uniform(0, 180)) + (x, y))
                screws.append(_sk(_circle(x, y, screw_r) - slot))
    return Design("grey", [Layer("black", _union(screws), c.hgt(0.5), taper=20, name="screws"),
                           Layer("yellow", ring, ring_h), Layer("black", hazard, ring_h, name="hazard stripes"),
                           Layer("red", _circle(0, y0, r_btn), solids=[Pos(0, y0, 0) * cap])])


def _grass(c: Ctx) -> Design:
    """Tufts of upright blades, some low patches of clover and a few flowers."""
    flowers = c.scatter(max(1, int(c.area / 550)), 3 * c.k, 3 * c.k, 2.0)
    clover_xy = c.scatter(max(1, int(c.area / 700)), 3.5 * c.k, 3.5 * c.k, 1.0, avoid=flowers)
    pads, tufts = [], []
    blade_w, blade_t = max(1.6, 1.8 * c.k), max(1.0, 1.0 * c.k)
    # The margin keeps the outer blades, which lean outwards, inside the tile.
    for x, y, _ in c.scatter(int(c.area / 60), 2.2 * c.k, 2.2 * c.k, -0.6 * c.k, margin=2.0 * c.k, avoid=flowers + clover_xy):
        # A fan of blades side by side along one direction, the outer ones leaning outwards.
        a0 = c.rng.uniform(0, 180)
        n = c.rng.randint(4, 5)
        blades = []
        for i in range(n):
            t = i / (n - 1) * 2 - 1  # -1 .. 1 across the fan
            hgt = c.rng.uniform(3.5, 6.0) * c.k * (1 - 0.25 * abs(t))
            lean = (1.6 * t + c.rng.uniform(-0.4, 0.4)) * c.k
            u = 0.9 * c.k * t
            bx, by = x + u * math.cos(math.radians(a0)), y + u * math.sin(math.radians(a0))
            twist = a0 + c.rng.uniform(-25, 25)
            blades.append(_fin([(-blade_w / 2, 0), (blade_w / 2, 0), (lean, hgt)], blade_t, twist, bx, by))
        tufts.append(_fuse(blades))
        pads.append(_circle(x, y, 0.9 * c.k + blade_w / 2 + 0.2))
    clover = []
    for x, y, r in clover_xy:
        for _ in range(c.rng.randint(3, 5)):  # a little patch of three-leaf clovers
            cx, cy = x + c.rng.uniform(-0.6, 0.6) * r, y + c.rng.uniform(-0.6, 0.6) * r
            lr, a0 = max(0.75, 0.8 * c.k), c.rng.uniform(0, 120)
            clover += [_circle(cx + lr * math.cos(math.radians(a0 + 120 * k)), cy + lr * math.sin(math.radians(a0 + 120 * k)), lr)
                       for k in range(3)]
    petals, hearts = [], []
    for x, y, _ in flowers:
        pr = max(0.8, 1.0 * c.k)
        petals += [_circle(x + 1.3 * pr * math.cos(a), y + 1.3 * pr * math.sin(a), pr) for a in np.radians(np.arange(5) * 72 + 90)]
        hearts.append(_circle(x, y, max(0.7, 0.8 * c.k)))
    return Design("green", [Layer("dark_green", _union(clover), c.hgt(0.5), taper=20, name="clover"),
                            Layer("dark_green", _union(pads), solids=tufts, name="grass blades"),
                            Layer("white", _union(petals), c.hgt(1.6), name="flowers"), Layer("yellow", _union(hearts), c.hgt(2.2), taper=25)])


def _wood(c: Ctx) -> Design:
    """Planks (some a little higher than others) with sunk seams and grain, knots and raised nail heads."""
    rows = max(1, round(c.h / (10 * c.k)))
    pitch = c.h / rows
    seam_w = c.line(0.9)
    seams, grain, nails, knots, high = [], [], [], [], []
    for j in range(rows + 1):
        y = -c.h / 2 + j * pitch
        seams.append(_rect(-c.w, y - seam_w / 2, c.w, y + seam_w / 2))
    for j in range(rows):
        y0 = -c.h / 2 + j * pitch
        joint = c.rng.uniform(-0.3, 0.3) * c.w
        seams.append(_rect(joint - seam_w / 2, y0, joint + seam_w / 2, y0 + pitch))
        for xa, xb in ((-c.w, joint), (joint, c.w)):
            if c.rng.random() < 0.4:
                high.append(_rect(xa, y0, xb, y0 + pitch))
        for dx in (-2.2 * c.k, 2.2 * c.k):
            for dy in (0.27, 0.73):
                if c.inside(joint + dx, y0 + dy * pitch, 1.5):
                    nails.append(_circle(joint + dx, y0 + dy * pitch, max(0.7, 0.8 * c.k)))
        for _ in range(3):
            x0 = c.rng.uniform(-c.w / 2, c.w / 2 - 8 * c.k)
            length = c.rng.uniform(8, 18) * c.k
            yy = y0 + c.rng.uniform(0.3, 0.7) * pitch
            xs = np.linspace(x0, x0 + length, 30)
            ys = yy + 0.6 * c.k * np.sin((xs - x0) / length * 2 * math.pi * c.rng.uniform(0.5, 1.2))
            pts = np.column_stack([xs, ys])
            grain.append(_stroke(pts, np.maximum(0.5, 0.9 * np.sin(np.linspace(0, math.pi, 30)) ** 0.4)))
        if c.rng.random() < 0.6:  # a knot: an oval ring around a dark centre
            kx = c.rng.uniform(-0.4, 0.4) * c.w
            if abs(kx - joint) > 5 * c.k and c.inside(kx, y0 + pitch / 2, 3 * c.k):
                ky, rx, ry = y0 + pitch / 2, 2.4 * c.k, max(1.4, 1.5 * c.k)
                a = np.linspace(0, 2 * math.pi, 40, endpoint=False)
                outer = _poly(np.column_stack([kx + rx * np.cos(a), ky + ry * np.sin(a)]))
                inner = _poly(np.column_stack([kx + (rx - 0.8) * np.cos(a), ky + (ry - 0.8) * np.sin(a)]))
                knots += [_sk(outer - inner), _poly(np.column_stack([kx + 0.45 * rx * np.cos(a), ky + 0.4 * ry * np.sin(a)]))]
    return Design("wood", [Layer("wood", _union(high), c.hgt(0.25)),
                           Layer("dark_wood", _union(grain), height=-c.hgt(0.3), name="grain"),
                           Layer("dark_wood", _union(knots), height=-c.hgt(0.3), name="knots"),
                           Layer("dark_wood", _union(seams), height=-c.hgt(0.6), name="seams"),
                           Layer("dark_wood", _union(nails), c.hgt(0.5), taper=35, name="nails")])


def _stones(c: Ctx, spacing: float, gap: float) -> tuple[list[np.ndarray], list[np.ndarray]]:
    """Random cobbles: shrunk Voronoi cells (gap apart) and the unshrunk ones."""
    seeds = np.array([(x, y) for x, y in c.grid(spacing, spacing * 0.9, stagger=True, jitter=spacing * 0.25)
                      if abs(x) < c.w / 2 + spacing and abs(y) < c.h / 2 + spacing])
    bound = max(c.w, c.h)
    return _voronoi_cells(seeds, gap, bound), _voronoi_cells(seeds, 0.0, bound)


def _cobblestone(c: Ctx) -> Design:
    """Cobbles in two shades with sunk joints and moss growing in some of the joints. Each
    stone has steeply sloping sides and a small top; the rough surface (see ROUGHNESS) makes
    every stone uneven."""
    cells, _ = _stones(c, 8 * c.k, c.line(1.2))
    grey, light = [], []
    for cell in cells:
        (light if c.rng.random() < 0.4 else grey).append(_poly(cell))
    joints = _sk(c.outline - _union(grey + light))
    moss = [_blob(x, y, r, c.rng, 10, 0.35) for x, y, r in c.scatter(max(1, int(c.area / 500)), 1.8 * c.k, 2.6 * c.k, 3.0)]
    moss = _sk(_union(moss) & joints) if moss else None
    bulge = c.hgt(1.1)
    return Design("grey", [Layer("grey", _union(grey), bulge, taper=40), Layer("light_grey", _union(light), bulge, taper=40),
                           Layer("dark_grey", joints, height=-c.hgt(0.4)),
                           Layer("green", moss, height=-c.hgt(0.2))])


def _ice(c: Ctx) -> Design:
    """Ice with sunk cracks, shine, trapped air bubbles, frost specks and snow drifts at the edges."""
    cracks = []
    for x, y, _ in c.scatter(max(3, int(c.area / 200)), 1.0, 1.0, 4 * c.k):
        cracks += _crack(c, x, y, c.rng.uniform(0, 360), c.rng.randint(4, 7), 3.5 * c.k)
    shine = [_poly(_rotate(np.array([[-0.5, -2.5], [0.5, -2.5], [0.5, 2.5], [-0.5, 2.5]]) * max(1, c.k), 40) + (x, y))
             for x, y, _ in c.scatter(int(c.area / 400), 2.5 * c.k, 2.5 * c.k, 1.0)]
    bubbles = []
    for x, y, _ in c.scatter(max(1, int(c.area / 600)), 2.5 * c.k, 2.5 * c.k, 2.0):
        bubbles += [_circle(x + c.rng.uniform(-2, 2) * c.k, y + c.rng.uniform(-2, 2) * c.k, c.rng.uniform(0.5, 0.9)) for _ in range(4)]
    frost = [_circle(x, y, r) for x, y, r in c.scatter(int(c.area / 50), 0.45, 0.6, 0.8)]
    drifts = []
    for _ in range(60):  # snow piled up against the edge in a couple of places
        if len(drifts) >= max(1, int(c.area / 800)):
            break
        x, y = c.rng.uniform(-c.w / 2, c.w / 2), c.rng.uniform(-c.h / 2, c.h / 2)
        if c.inside(x, y, 0.5) and not c.inside(x, y, 2.5 * c.k):
            drifts.append(_blob(x, y, c.rng.uniform(3.5, 5.0) * c.k, c.rng, 12, 0.2))
    return Design("ice", [Layer("white", _union(frost), name="frost"), Layer("light_blue", _union(shine), c.hgt(0.4), name="shine"),
                          Layer("light_blue", _union(bubbles), height=-c.hgt(0.3), name="bubbles"),
                          Layer("white", _union(cracks), height=-c.hgt(0.6), name="cracks"),
                          Layer("white", _union(drifts), c.hgt(0.9), taper=25, name="snow")])


LAVA_CRACK = 0.5  # mm; width of the glowing cracks in lava rock


def _lava(c: Ctx) -> Design:
    """Dark rock plates floating on glowing lava; the plates have glowing cracks, the lava bubbles."""
    cells, full = _stones(c, 9 * c.k, c.line(1.8))
    corners = {(round(x, 1), round(y, 1)) for cell in full for x, y in cell}
    bubbles = [_circle(x, y, max(0.9, 1.1 * c.k)) for x, y in sorted(corners)
               if c.inside(x, y, 1.5) and c.rng.random() < 0.35]
    rock_h = c.hgt(1.5)
    rocks, glows, cut_rocks = [], [], []
    for cell in cells:
        region = _sk(c.outline & _poly(cell))
        if not region.faces():
            continue
        # Each rock as a solid with sloping sides; glowing cracks are cut into it afterwards
        # (cutting them into the outline first would give awkward sloped faces).
        rock = _fuse(_raised(region, rock_h, 20))
        size = float(np.ptp(cell[:, 0]) + np.ptp(cell[:, 1])) / 2
        crack = _lava_cracks(c, cell, size) if size > 4 * c.k and c.rng.random() < 0.2 else None  # about 1 in 5
        crack = _sk(crack & region) if crack is not None else None  # inside the rock and the tile
        if crack is None or not crack.faces():
            rocks.append(region)
        else:
            rocks.append(_sk(region - crack))  # the lava colour runs on under the crack
            # Cut through the whole rock, so a crack that reaches the edge opens onto the lava;
            # the glow fills it to just under the rock's top (and follows its sloping sides).
            whole = rock
            rock = Part((rock - Pos(0, 0, -1) * extrude(crack, amount=rock_h + 2)).wrapped)
            glow = Part((extrude(crack, amount=rock_h - 0.2) & whole).wrapped)
            if glow.solids():
                glows.append(glow)
        cut_rocks.append(rock)
    return Design("orange", [Layer("dark_rock", _union(rocks), solids=cut_rocks),
                             Layer("orange", None, solids=glows),
                             Layer("yellow", _union(bubbles), c.hgt(0.6), taper=30)])


def _tapered(points, w0: float, w1: float) -> Sketch | None:
    """Band along a polyline whose width goes from w0 at the first point to w1 at the last."""
    pts = np.asarray(points, dtype=float)
    seg = np.hypot(*np.diff(pts, axis=0).T)
    widths = w0 + (w1 - w0) * np.concatenate([[0], np.cumsum(seg)]) / max(seg.sum(), 1e-9)
    parts = []
    for (p0, p1), wa, wb in zip(zip(pts[:-1], pts[1:]), widths[:-1], widths[1:]):
        d = (p1 - p0) / max(np.linalg.norm(p1 - p0), 1e-9)
        n = np.array([-d[1], d[0]])
        parts.append(_poly([p0 - n * wa / 2, p1 - n * wb / 2, p1 + n * wb / 2, p0 + n * wa / 2]))
    parts += [_circle(x, y, w / 2, 12) for (x, y), w in zip(pts[1:-1], widths[1:-1])]
    return _union(parts)


def _lava_cracks(c: Ctx, cell: np.ndarray, size: float) -> Sketch | None:
    """Glowing cracks in a lava rock: mostly from a point on its edge (open to the lava there)
    jagged towards the middle, with short side branches; sometimes
    a crack only inside the rock, and sometimes a short second one from the edge."""
    centre = cell.mean(axis=0)
    mouth = tip = LAVA_CRACK  # one width all along

    def from_edge(reach: float):
        for _ in range(8):
            i = c.rng.randrange(len(cell))
            p = cell[i] + c.rng.uniform(0.25, 0.75) * (cell[(i + 1) % len(cell)] - cell[i])
            if c.inside(*p, 1.5):  # not on the tile's own edge
                heading = math.degrees(math.atan2(*(centre - p)[::-1])) + c.rng.uniform(-25, 25)
                return p, heading, reach * float(np.linalg.norm(centre - p))
        return None

    def jagged(p, heading, length, steps, spread=28):
        pts = [np.asarray(p, dtype=float)]
        for _ in range(steps):
            heading += c.rng.uniform(-spread, spread)
            s = length / steps * c.rng.uniform(0.7, 1.3)
            pts.append(pts[-1] + s * np.array([math.cos(math.radians(heading)), math.sin(math.radians(heading))]))
        return pts, heading

    parts = []
    starts = []
    if c.rng.random() < 0.75:
        start = from_edge(c.rng.uniform(1.3, 1.7))
        if start:
            p, heading, length = start
            p = p - 1.0 * np.array([math.cos(math.radians(heading)), math.sin(math.radians(heading))])  # begin in the lava
            starts.append((p, heading, length + 1.0, mouth))
            if c.rng.random() < 0.4:
                second = from_edge(c.rng.uniform(0.5, 0.8))
                if second:
                    q, h2, l2 = second
                    q = q - 1.0 * np.array([math.cos(math.radians(h2)), math.sin(math.radians(h2))])
                    starts.append((q, h2, l2 + 1.0, 0.85 * mouth + 0.15 * tip))
    if not starts:  # a crack inside the rock, widest in the middle
        a = c.rng.uniform(0, 360)
        for h in (a, a + 180 + c.rng.uniform(-30, 30)):
            starts.append((centre, h, 0.3 * size, 0.9 * mouth))
    for p, heading, length, width in starts:
        steps = max(3, round(length / (1.6 * c.k)))
        pts, _ = jagged(p, heading, length, steps)
        parts.append(_tapered(pts, width, tip))
        # Side branches from the wider part, thinner and short.
        for j in range(1, len(pts) - 1):
            if c.rng.random() < 0.35:
                w = width + (tip - width) * j / (len(pts) - 1)
                side = math.degrees(math.atan2(*(pts[j + 1] - pts[j])[::-1])) + c.rng.choice((-1, 1)) * c.rng.uniform(35, 65)
                bpts, _ = jagged(pts[j], side, length * c.rng.uniform(0.2, 0.35), 2, 20)
                parts.append(_tapered(bpts, max(tip, 0.8 * w), tip))
    return _union([s for s in parts if s is not None])


def centre_shrink(cell: np.ndarray, factor: float) -> np.ndarray:
    """A convex polygon scaled about its centre."""
    centre = cell.mean(axis=0)
    return centre + factor * (cell - centre)


def _finish(c: Ctx) -> Design:
    nx, ny = max(2, round(c.w / (10 * c.k))), max(2, round(c.h / (10 * c.k)))
    cw, ch = c.w / nx, c.h / ny
    squares = [_rect(x, y, x + cw, y + ch)
               for j in range(ny) for i in range(nx) if (i + j) % 2 == 0
               for x, y in [(-c.w / 2 + i * cw, -c.h / 2 + j * ch)]]
    return Design("white", [Layer("black", _union(squares), c.hgt(0.5))])


def _arrow(c: Ctx) -> Design:
    """Raised arrow on a conveyor belt: grooves across the belt and a raised rail on each side."""
    s = 2 * c.inr
    pts = [(-0.11 * s, -0.4 * s), (0.11 * s, -0.4 * s), (0.11 * s, 0.02 * s), (0.3 * s, 0.02 * s), (0, 0.4 * s),
           (-0.3 * s, 0.02 * s), (-0.11 * s, 0.02 * s)]
    pts = [(x, y + c.cy) for x, y in pts]
    step = 3.5 * c.k
    grooves = [_rect(-c.w, y - 0.5, c.w, y + 0.5) for y in np.arange(-c.h / 2, c.h / 2 + step, step)]
    rail = max(1.5, 2 * c.k)
    rails = [_rect(sx * c.w / 2 - rail, -c.h, sx * c.w / 2 + rail, c.h) for sx in (-1, 1)] if c.p.shape in ("square", "rectangle") else []
    return Design("dark_grey", [Layer("dark_grey", _union(grooves), height=-c.hgt(0.4)),
                                Layer("dark_grey", _union(rails), c.hgt(1.0)),
                                Layer("yellow", _poly(pts), c.hgt(1.2), taper=10)])


def _portal(c: Ctx) -> Design:
    """Swirling teleporter: raised spiral arms and rim, white centre, white runes around it."""
    radius, y0 = 0.84 * c.inr, c.cy
    rim_w = max(1.5, 1.5 * c.k)
    rim = _sk(_circle(0, y0, radius + rim_w) - _circle(0, y0, radius))
    runes = []
    rr = radius + rim_w + 2.2 * c.k
    for k, a in enumerate(np.linspace(0, 360, 12, endpoint=False)):
        x, y = rr * math.cos(math.radians(a)), y0 + rr * math.sin(math.radians(a))
        if not c.inside(x, y, 1.6 * c.k):
            continue
        if k % 3 == 0:
            runes.append(_circle(x, y, max(0.7, 0.8 * c.k)))
        else:  # a short tick, alternately along and across the circle
            d = 1.2 * c.k
            ang = a + (90 if k % 3 == 1 else 0)
            runes.append(_polyline(_rotate(np.array([[-d, 0.0], [d, 0.0]]), ang) + (x, y), MIN_LINE))
    return Design("dark_purple", [Layer("violet", _union(_spiral_arms(radius, y0)), c.hgt(1.0), name="spiral"), Layer("violet", rim, c.hgt(1.8), name="rim"),
                                  Layer("white", _union(runes), c.hgt(0.6), name="runes"),
                                  Layer("white", _circle(0, y0, 0.14 * radius), c.hgt(2.2), taper=30, name="glow")])


def _spiral_arms(radius: float, y0: float = 0.0) -> list[Sketch]:
    """Three spiral arms around (0, y0), widening outwards, reaching `radius`."""
    arms = []
    t = np.linspace(0, 1, 60)
    for k in range(3):
        theta = 2 * math.pi * k / 3 + t * 1.3 * math.pi
        r = 0.12 * radius + t * 0.88 * radius
        pts = np.column_stack([r * np.cos(theta), y0 + r * np.sin(theta)])
        arms.append(_stroke(pts, np.maximum(MIN_LINE, (0.06 + 0.14 * t) * radius)))
    return arms


def _portal_upright(c: Ctx) -> Design:
    """A standing arch of even width around an opening down to the floor that a game piece can
    walk through; a thin white glow lines the opening and white gems are set into the arch,
    showing on both faces. The round top of the opening needs supports when printed (or
    bridges with a little sag)."""
    radius = 0.85 * c.inr  # outside of the ring
    cz = 0.8 * radius  # centre of the ring above the floor
    r_in = 0.6 * radius  # the opening: round, with straight sides down to the floor
    lining = max(1.0, 0.08 * radius)
    t_ring = max(4.0, 5 * c.k)

    def opening(r):
        """Round-topped opening of radius r with straight sides down to the floor (its roof
        needs supports or bridges with a little sag)."""
        return [(r, 0.0)] + [(r * math.cos(t), cz + r * math.sin(t)) for t in np.linspace(0, math.pi, 48)] + [(-r, 0.0)]

    def slab(sketch, thickness):
        return extrude(Plane.XZ * sketch, amount=thickness / 2, both=True)

    # The outside follows the opening (round top, straight sides), so the band is equally wide all round.
    ring = slab(_sk(_poly(opening(radius)) - _poly(opening(r_in + lining))), t_ring)
    glow = slab(_sk(_poly(opening(r_in + lining)) - _poly(opening(r_in))), t_ring)
    mid = (radius + r_in + lining) / 2  # middle of the band
    gem_r = max(0.9, 0.22 * (radius - r_in - lining))
    spots = [(mid * math.cos(math.radians(a)), cz + mid * math.sin(math.radians(a))) for a in (30, 90, 150)]
    spots += [(sx * mid, 0.4 * cz) for sx in (-1, 1)]
    gems = _fuse([Pos(x, 0, z) * Rot(90, 0, 0) * Cylinder(gem_r, t_ring + 1.0) for x, z in spots])
    ring = ring - gems
    shift = Pos(0, c.cy, 0)
    footprint = _sk(_rect(-radius, c.cy - t_ring / 2, radius, c.cy + t_ring / 2)
                    - _rect(-r_in - lining, c.cy - t_ring, r_in + lining, c.cy + t_ring))
    swirl = _union(_spiral_arms(0.9 * r_in, 0.0))
    swirl = Pos(0, c.cy, 0) * swirl if swirl is not None else None
    # An old flagstone floor with sunk joints (made uneven by the rough surface, see ROUGHNESS).
    pitch, joint = 9 * c.k, c.line(1.0)
    flags = [_rect(-c.w, y - joint / 2, c.w, y + joint / 2) for y in np.arange(-c.h, c.h, pitch)]
    for j, y in enumerate(np.arange(-c.h, c.h, pitch)):
        flags += [_rect(x - joint / 2, y, x + joint / 2, y + pitch) for x in np.arange(-c.w, c.w, pitch) + (pitch / 2 if j % 2 else 0)]
    return Design("dark_purple", [
        Layer("dark_purple", _union(flags), height=-c.hgt(0.6)),
        Layer("violet", swirl, c.hgt(0.4), name="swirl"),  # a small swirl on the floor in the opening
        Layer("violet", footprint, solids=[shift * ring], name="portal"),
        Layer("white", None, solids=[shift * glow, shift * gems], name="gems"),
    ])


def _pit(c: Ctx) -> Design:
    """Sunk black hole with a raised, cracked rim, rubble around it and a pair of eyes in the dark."""
    y0, r = c.cy, 0.6 * c.inr
    rim_r = r + max(2.0, 2.5 * c.k)
    rim = _blob(0, y0, rim_r, c.rng, 14, 0.08)
    cracks = []
    for a in np.linspace(0, 360, 7, endpoint=False) + c.rng.uniform(0, 50):
        a = math.radians(a + c.rng.uniform(-15, 15))
        rr = r + 1.5 * c.k
        pts = [(rr * math.cos(a), y0 + rr * math.sin(a))]
        heading = a
        for _ in range(c.rng.randint(3, 4)):
            heading += math.radians(c.rng.uniform(-35, 35))
            step = c.rng.uniform(1.6, 2.6) * c.k
            pts.append((pts[-1][0] + step * math.cos(heading), pts[-1][1] + step * math.sin(heading)))
        if c.inside(*pts[-1], 1.0):
            cracks.append(_polyline(pts, MIN_LINE))
    rubble = []
    for _ in range(40):
        if len(rubble) >= 8:
            break
        a, d = c.rng.uniform(0, 2 * math.pi), rim_r + c.rng.uniform(1.0, 5.0) * c.k
        x, y = d * math.cos(a), y0 + d * math.sin(a)
        rad = c.rng.uniform(0.6, 1.2) * c.k
        if c.inside(x, y, rad + 0.5):
            rubble.append(_blob(x, y, rad, c.rng, 6, 0.25))
    depth = min(c.hgt(1.5), c.p.thickness - c.p.inlay_depth - 1.0)
    eye = max(0.7, 0.9 * c.k)
    a = np.linspace(0, 2 * math.pi, 16, endpoint=False)
    eyes = _union([_poly(np.column_stack([sx * 1.8 * c.k + eye * 1.3 * np.cos(a), y0 + 0.5 * c.k + eye * 0.75 * np.sin(a)]))
                   for sx in (-1, 1)])
    return Design("grey", [Layer("dark_grey", rim, c.hgt(1.0), taper=30, name="rim"),
                           Layer("dark_grey", _union(cracks), height=-c.hgt(0.5), name="cracks"),
                           Layer("dark_grey", _union(rubble), c.hgt(0.8), taper=25, name="rubble"),
                           Layer("black", _blob(0, y0, r, c.rng, 14, 0.06), height=-depth),
                           Layer("yellow", eyes, height=-depth)])


def _star_tile(c: Ctx) -> Design:
    """Raised gold star with a higher inner star (a cut gem), sparkles and tiny distant stars."""
    y0, r = c.cy, 0.8 * c.inr
    big = _star(0, y0, r, 0.42 * r)
    core = _star(0, y0, 0.55 * r, 0.55 * 0.42 * r)
    sparkle_xy = c.scatter(int(c.area / 400), 2.2 * max(1, c.k), 2.8 * max(1, c.k), 0.5, avoid=[(0, y0, r)])
    sparkles = [_star(x, y, rr, 0.32 * rr, 4, 0) for x, y, rr in sparkle_xy]
    dots = [_circle(x, y, rr) for x, y, rr in c.scatter(int(c.area / 120), 0.45, 0.6, 1.5, avoid=[(0, y0, r)] + sparkle_xy)]
    return Design("blue", [Layer("white", _union(dots), name="sparkles"), Layer("white", _union(sparkles), c.hgt(0.6), name="sparkles"),
                           Layer("gold", big, c.hgt(1.5), taper=15, name="star"), Layer("gold", core, c.hgt(2.3), taper=20, name="star")])


def _star_upright(c: Ctx) -> Design:
    """A star standing on its two lower points, bevelled on both faces like a gem, with a thin
    plinth in the notch between those points."""
    radius = 0.85 * c.inr
    # Inner corners at half the radius: then the undersides of the side points are no
    # steeper than 45 degrees, and the plinth fills the notch between the lower points.
    r_in = 0.5 * radius
    sink = min(0.5, c.p.thickness - 1.0)  # the lower points reach this far into the floor, to anchor the star
    tip_z = -radius * math.cos(math.radians(36))  # lower points, relative to the centre
    cz = -tip_z - sink
    thick = max(4.0, 5 * c.k)
    face = Plane.XZ * _star(0, cz, radius, r_in)
    half = extrude(face, amount=thick / 2)
    try:
        bevel = extrude(face, amount=thick / 2, taper=25)
        if bevel.is_valid and 0 < bevel.volume < half.volume and bevel.tessellate(0.05, 0.3)[1]:
            half = bevel
    except Exception:
        pass
    star = Part((half + mirror(half, Plane.XZ)).clean().wrapped)
    # A small, thin plinth low in the notch between the lower points (it braces them; the
    # points stand out in front of it on both faces).
    plinth_w = 0.5 * radius
    plinth_t = max(1.2, 0.3 * thick)
    plinth = extrude(Plane.XZ * _rect(-plinth_w, 0, plinth_w, 0.5 * (cz - r_in)), amount=plinth_t / 2, both=True) - star
    shift = Pos(0, c.cy, 0)
    tip_x = radius * math.sin(math.radians(36))
    pad = max(1.5, 0.12 * radius)
    sparkles = [_star(x, y, rr, 0.32 * rr, 4, 0) for x, y, rr in
                c.scatter(int(c.area / 400), 2.2 * max(1, c.k), 2.8 * max(1, c.k), 0.5,
                          avoid=[(x, c.cy, thick) for x in np.linspace(-tip_x - pad, tip_x + pad, 9)])]
    dots = [_circle(x, y, rr) for x, y, rr in c.scatter(int(c.area / 120), 0.45, 0.6, 1.5,
                                                        avoid=[(x, c.cy, thick) for x in np.linspace(-tip_x - pad, tip_x + pad, 9)])]
    return Design("blue", [
        Layer("white", _union(dots), name="sparkles"),
        Layer("white", _union(sparkles), c.hgt(0.6), name="sparkles"),
        Layer("blue", None, solids=[shift * plinth]),
        Layer("gold", None, solids=[shift * star]),
    ])


TREE_UNDERSIDE = 70.0  # degrees from upright: how flat the underside of a tier of foliage may be (75 prints fine)


def _tree(c: Ctx) -> Design:
    """A fir tree standing on the grass: three tiers of foliage on a brown trunk, with roots,
    a patch of bare earth, pine cones and moss round it. The undersides of the tiers are
    flat overhangs (TREE_UNDERSIDE), which print without supports. The trunk stops where the
    foliage starts: above that every layer is all foliage, printed in one colour."""
    y0, rt = c.cy, max(2.4, 0.18 * c.inr)  # centre and trunk radius (thick, so it is strong)
    shift = Pos(0, y0, 0)
    rise = 1 / math.tan(math.radians(TREE_UNDERSIDE))  # the underside rises this much per mm outwards
    z_bottom = max(4.0, 0.3 * c.inr)  # where the lowest tier starts, on the trunk
    tiers, rim, prev_cone = [], None, 0.0
    for frac in (0.74, 0.55, 0.37):
        r = frac * c.inr
        cone = 1.2 * r  # height of the cone above the tier's rim
        rim = z_bottom + rise * (r - rt) if rim is None else rim + 0.55 * prev_cone
        zb = rim - rise * (r - rt)
        profile = Plane.XZ * Polygon((0, zb), (rt, zb), (r, rim), (r - 0.4, rim + 0.4), (0, rim + cone), align=None)
        tiers.append(revolve(profile, Axis.Z))
        prev_cone = cone
    trunk = Cylinder(rt, z_bottom, align=(Align.CENTER, Align.CENTER, Align.MIN))
    foliage = _fuse(tiers)
    # Roots: raised, and fused with the trunk (they start inside it), so they are joined to it.
    roots = []
    a0 = c.rng.uniform(0, 360)
    for j in range(5):
        a = math.radians(a0 + j * 72 + c.rng.uniform(-15, 15))
        length = c.rng.uniform(3.5, 5.5) * c.k
        bend = math.radians(c.rng.uniform(-20, 20))
        pts = [((rt - 1.0) * math.cos(a), y0 + (rt - 1.0) * math.sin(a)),
               ((rt + 0.5 * length) * math.cos(a), y0 + (rt + 0.5 * length) * math.sin(a)),
               ((rt + length) * math.cos(a + bend / 2), y0 + (rt + length) * math.sin(a + bend / 2))]
        roots.append(_polyline(pts, c.line(1.4)))
    roots_region = _union(roots)
    wood = _fuse([shift * trunk] + _raised(roots_region, c.hgt(0.7), 25))
    footprint = _union([_circle(0, y0, rt + 0.1), roots_region])  # (a little wider: the circle is a polygon)
    # Bare earth round the trunk, pine cones and moss further out.
    patch = _blob(0, y0, rt + 3.0 * c.k, c.rng, n=11, jitter=0.2)
    keep_out = [(0, y0, rt + 6.5 * c.k)]
    cones = []
    for x, y, r in c.scatter(max(2, int(c.area / 450)), 1.2 * c.k, 1.5 * c.k, 1.5, margin=0.8, avoid=keep_out):
        cones.append(_poly(_teardrop(x, y, r, 2.4 * r, c.rng.uniform(0, 360))))
    moss = [_blob(x, y, r, c.rng) for x, y, r in
            c.scatter(max(2, int(c.area / 350)), 1.5 * c.k, 3.0 * c.k, 1.0, avoid=keep_out)]
    return Design("green", [
        Layer("dark_green", _union(moss), c.hgt(0.4), taper=20, name="moss"),
        Layer("brown", _union(cones), c.hgt(1.0), taper=25, name="pine cones"),
        Layer("brown", patch, name="earth"),
        Layer("dark_brown", footprint, solids=[wood]),
        Layer("dark_green", None, solids=[shift * foliage], name="foliage"),
    ])


def _hull_outline(length: float, beam: float, y0: float, n: int = 16) -> np.ndarray:
    """Outline of a hull seen from above, pointing to +y: a flat stern at y0 - length/2, straight
    sides and a pointed bow over the front 40 %. Always 2n + 1 points (for lofting)."""
    bow = 0.4 * length
    t = np.linspace(-length / 2, length / 2, n + 1)
    u = np.clip((t - (length / 2 - bow)) / bow, 0, 1)
    half = beam / 2 * (1 - u ** 2)
    right = np.column_stack([half[:-1], y0 + t[:-1]])
    left = np.column_stack([-half[:-1], y0 + t[:-1]])[::-1]
    return np.vstack([right, [[0, y0 + length / 2]], left])


def _ship(c: Ctx) -> Design:
    """A sailing ship on the water: a wooden hull whose sides flare out at 27 degrees (so it
    prints without supports) with a cabin and a mast carrying a mainsail and a jib, upright
    white plates standing on the deck. It sails to +X (to +Y on a tile longer in y), so the
    preview shows it side-on. Waves round it and a white wake behind."""
    along_y = c.h > c.w
    turn = 0.0 if along_y else -90.0  # the ship is drawn sailing to +y, then turned

    def place(pts):  # ship coordinates (sailing to +y, centred on 0) to tile coordinates
        return _rotate(np.asarray(pts, dtype=float), turn) + (0, c.cy)

    move = Pos(0, c.cy, 0) * Rot(0, 0, turn)
    length, beam = 1.7 * c.inr, 0.6 * c.inr
    while length > 10 and not all(c.inside(x, y, 1.0) for x, y in place(_hull_outline(length, beam, 0))):
        length, beam = 0.95 * length, 0.95 * beam  # e.g. on a triangle, which narrows at the top
    k = length / 34  # the ship's own scale (34 mm long on a 40 mm tile)
    depth = max(3.0, 5 * k)  # hull height above the water
    flare = 0.5 * depth
    deck_pts = _hull_outline(length, beam, 0)
    bottom_pts = _hull_outline(length - 2 * flare, beam - 2 * flare, 0)
    hull = loft([Polygon(*map(tuple, bottom_pts), align=None).face(),
                 Pos(0, 0, depth) * Polygon(*map(tuple, deck_pts), align=None).face()])
    rail = max(1.2, 1.4 * k)
    sink = min(0.8, 0.3 * depth)
    well = _sk(offset(_poly(deck_pts), -rail))  # the deck lies `sink` below the rail
    hull = Part((hull - Pos(0, 0, depth - sink) * extrude(well, amount=sink + 1)).wrapped)
    deck = depth - sink
    # Cabin at the stern, mast a little ahead of the middle.
    cab_l, cab_w, cab_h = 0.2 * length, 0.45 * beam, max(2.0, 3 * k)
    cab_y = -length / 2 + rail + 0.5 + cab_l / 2
    cabin = Pos(0, cab_y, deck) * Box(cab_w, cab_l, cab_h, align=(Align.CENTER, Align.CENTER, Align.MIN))
    roof = Pos(0, cab_y, deck + cab_h) * extrude(_rect(-cab_w / 2 - 0.4, -cab_l / 2 - 0.4, cab_w / 2 + 0.4, cab_l / 2 + 0.4),
                                                    amount=0.6, taper=40)
    mast_y, mast_r = 0.08 * length, max(1.0, 1.1 * k)
    top = deck + 1.05 * length
    mast = Pos(0, mast_y, deck) * Cylinder(mast_r, top - deck, align=(Align.CENTER, Align.CENTER, Align.MIN))
    sail_t = max(1.2, 1.2 * k)

    def plate(points):  # an upright plate along the ship (in the YZ plane), sail_t thick
        return extrude(Plane.YZ * Polygon(*points, align=None), amount=sail_t / 2, both=True)

    head = top - max(2.0, 2.5 * k)
    clew = cab_y + cab_l / 2 + 1.0  # the mainsail stands on the deck, ahead of the cabin
    main = plate([(mast_y, deck), (mast_y, head), (clew, deck)])
    bow_y = length / 2 - 0.18 * length  # where the deck is still wide enough for the jib
    jib = plate([(mast_y, deck), (mast_y, 0.78 * head + 0.22 * deck), (bow_y, deck)])
    sails = Part((main + jib - mast).wrapped)
    # The water: waves away from the ship, a wake behind it and bow waves along its sides.
    keep = _sk(offset(_poly(place(deck_pts)), 1.5 * c.k))
    length_w, pitch_y = 11 * c.k, 6.5 * c.k
    waves = []
    for x, y in c.grid(length_w * 1.3, pitch_y, stagger=True, jitter=0.8 * c.k):
        if c.inside(x, y, 1.5 * c.k):
            waves.append(_wave(x, y, length_w, 1.1 * c.k, c.line(1.5)))
    stern = -length / 2
    wake = []
    for side in (-1, 1):
        wake.append(_polyline(place([(side * (beam / 2 + 0.5), stern - 1.5 * c.k), (side * (beam / 2 + 6 * c.k), stern - 9 * c.k),
                                     (side * (beam / 2 + 9 * c.k), stern - 16 * c.k)]), c.line(1.4)))
        bx = side * (0.5 * beam + 2.6 * c.k)
        wake.append(_polyline(place([(side * 1.8 * c.k, length / 2 + 1.0 * c.k), (bx, length / 2 - 0.3 * length),
                                     (bx + side * 2 * c.k, length / 2 - 0.45 * length)]), c.line(1.2)))
    foam = [_circle(x, y, r) for x, y, r in c.scatter(max(2, int(c.area / 300)), 0.6 * c.k, 0.9 * c.k, 1.0,
                                                      avoid=[(x, y, beam) for x, y in place([(0, t) for t in np.linspace(-length / 2, length / 2, 7)])])]

    def away(regions):
        u = _union([r for r in regions if r is not None])
        return _sk(u - keep) if u is not None else None

    return Design("blue", [
        Layer("light_blue", away(waves), c.hgt(0.8), taper=15),
        Layer("white", away(wake), c.hgt(0.7), taper=20, name="foam"),
        Layer("white", away(foam), c.hgt(0.9), taper=25, name="foam"),
        Layer("wood", _poly(place(bottom_pts)), solids=[move * hull]),
        Layer("dark_brown", None, solids=[move * cabin, move * Part(roof.wrapped), move * mast]),
        Layer("white", None, solids=[move * sails], name="sails"),
    ])


def _bulb(c: Ctx) -> Design:
    """A light bulb standing on its screw socket (black insulator, steel thread), shining:
    yellow rays on a dark floor. The glass is round on top; below its widest point it
    narrows to the socket, no flatter than 50 degrees from upright, so it prints without
    supports."""
    y0 = c.cy
    shift = Pos(0, y0, 0)
    big = 0.45 * c.inr  # radius of the glass
    rs = 0.5 * big  # radius of the socket
    band = max(1.0, 0.15 * big)  # black insulator at the bottom
    sock_h = 0.8 * big
    n = max(2, round((sock_h - band) / max(1.2, 0.25 * big)))
    pitch = (sock_h - band) / n
    groove = min(0.5, 0.4 * pitch)
    prof = [(0, band), (rs, band)]
    for i in range(n):  # the thread: the outward slopes are 40 degrees from upright at most
        z = band + i * pitch
        prof += [(rs - groove, z + pitch / 2), (rs, z + pitch)]
    prof.append((0, sock_h))
    socket = revolve(Plane.XZ * Polygon(*prof, align=None), Axis.Z)
    insulator = Cylinder(rs, band, align=(Align.CENTER, Align.CENTER, Align.MIN))
    neck = 0.85 * rs
    low = math.radians(50)  # where the neck meets the round glass, below its middle
    zc = sock_h + (big * math.cos(low) - neck) + big * math.sin(low)  # the neck widens at 45 degrees
    glass = [(0, sock_h), (neck, sock_h)] + [(big * math.cos(t), zc + big * math.sin(t))
                                             for t in np.linspace(-low, math.pi / 2, 28)]
    bulb = revolve(Plane.XZ * Polygon(*glass, align=None), Axis.Z)
    rays = []
    r0 = rs + max(1.5, 2.0 * c.k)
    for i in range(16):  # long and short rays in turn
        a = math.radians(i * 22.5 + 11.25)
        r1 = (0.95 if i % 2 == 0 else 0.72) * c.inr
        half = (0.07 if i % 2 == 0 else 0.06) * r1
        tip = (r0 * math.cos(a), y0 + r0 * math.sin(a))
        side = np.array([-math.sin(a), math.cos(a)]) * half
        end = np.array([r1 * math.cos(a), y0 + r1 * math.sin(a)])
        rays.append(_poly([tip, tuple(end + side), tuple(end - side)]))
    return Design("dark_grey", [
        Layer("yellow", _union(rays), c.hgt(0.6), taper=20, name="rays"),
        Layer("black", _circle(0, y0, rs + 0.1), solids=[shift * insulator]),
        Layer("steel", None, solids=[shift * Pos(0, 0, 0) * socket]),
        Layer("yellow", None, solids=[shift * bulb], name="bulb"),
    ])


def _key(c: Ctx) -> Design:
    """An old gold key lying flat, raised, on a dark red cushion with a few sparkles: a ring
    bow with a hole, a collar, the shaft and a bit with notches."""
    y0 = c.cy
    length = 1.7 * c.inr

    def corners(n):
        bow_r, bit_h, sw = 0.2 * n, 0.2 * n, max(2.0, 0.075 * n)
        return [(-n / 2, y0 - bow_r), (-n / 2, y0 + bow_r), (n / 2, y0 + sw / 2), (n / 2, y0 - sw / 2 - bit_h)]

    while length > 12 and not all(c.inside(x, y, 1.0) for x, y in corners(length)):
        length *= 0.95  # e.g. on a triangle
    bow_r, sw = 0.2 * length, max(2.0, 0.075 * length)
    bx = -length / 2 + bow_r
    bow = _sk(_circle(bx, y0, bow_r) - _circle(bx, y0, 0.55 * bow_r))
    shaft = _rect(bx + 0.8 * bow_r, y0 - sw / 2, length / 2, y0 + sw / 2)
    bit_l, bit_h = 0.25 * length, 0.2 * length
    x1 = length / 2
    bit = _rect(x1 - bit_l, y0 - sw / 2 - bit_h, x1, y0)
    notch = max(1.2, bit_l / 5)
    bit = _sk(bit - _rect(x1 - 0.66 * bit_l - notch / 2, y0 - sw / 2 - bit_h - 1, x1 - 0.66 * bit_l + notch / 2, y0 - sw / 2 - 0.45 * bit_h)
              - _rect(x1 - 0.3 * bit_l - notch / 2, y0 - sw / 2 - bit_h - 1, x1 - 0.3 * bit_l + notch / 2, y0 - sw / 2 - 0.7 * bit_h))
    cx = bx + bow_r + 0.05 * length
    collar = _union([_rect(cx + d, y0 - 0.085 * length, cx + d + max(1.2, 0.035 * length), y0 + 0.085 * length)
                     for d in (0.0, 0.07 * length)])
    gold = _union([bow, shaft, bit])
    avoid = [(x, y0 - 0.05 * length, 0.25 * length) for x in np.linspace(-length / 2 + bow_r, length / 2 - 0.1 * length, 5)]
    sparkles = [_star(x, y, rr, 0.32 * rr, 4, 0) for x, y, rr in
                c.scatter(int(c.area / 450), 2.0 * max(1, c.k), 2.6 * max(1, c.k), 0.5, avoid=avoid)]
    return Design("dark_red", [Layer("white", _union(sparkles), c.hgt(0.6), name="sparkles"),
                               Layer("gold", gold, c.hgt(1.6), taper=15, name="key"),
                               Layer("gold", collar, c.hgt(2.2), taper=20, name="key")])


def _weight(c: Ctx) -> Design:
    """A cartoon "100t" weight that has just landed: a dark iron block narrowing upwards with
    a handle on top and "100t" set into its front face (white), on cracked earth with chips."""
    y0 = c.cy
    shift = Pos(0, y0, 0)
    b = 1.25 * c.inr  # bottom side (fits in the largest circle inside the tile)
    t, h = 0.62 * b, 0.62 * b
    block = loft([Rectangle(b, b).face(), Pos(0, 0, h) * Rectangle(t, t).face()])
    hw, hh = 0.55 * t, 0.34 * t  # the handle: an arch across the top
    bar = max(2.0, 0.13 * t)
    arch = _sk(_rect(-hw / 2, 0, hw / 2, hh) - _rect(-hw / 2 + bar, -1, hw / 2 - bar, hh - bar))
    handle = Pos(0, 0, h) * extrude(Plane.XZ * arch, amount=max(2.0, 0.12 * t), both=True)
    iron = _fuse([block, handle])
    # "100t" set into the sloping front face (towards -y), flush.
    up = np.array([0.0, (b - t) / 2, h])
    normal = np.array([0.0, -h, (b - t) / 2])
    face = Plane(origin=(0, -(b + t) / 4, h / 2), x_dir=(1, 0, 0), z_dir=tuple(normal / np.linalg.norm(normal)))
    size = 0.25 * b
    letters = extrude(face * printable_text("100t", size), amount=-0.8) & block
    iron = Part((iron - letters).wrapped)
    cracks = []
    for i in range(8):
        side = i % 4
        u = c.rng.uniform(-0.4, 0.4) * b
        x, y, ang = [(u, -b / 2, -90), (b / 2, u, 0), (u, b / 2, 90), (-b / 2, u, 180)][side]
        cracks += _crack(c, x, y0 + y, ang + c.rng.uniform(-30, 30), 4, 3.0 * c.k)
    chips = [_blob(x, y, r, c.rng, n=6) for x, y, r in c.scatter(max(3, int(c.area / 200)), 0.7 * c.k, 1.3 * c.k, 1.0,
                                                                avoid=[(0, y0, 0.75 * b)])]
    return Design("brown", [
        Layer("black", _union(cracks), height=-0.6),
        Layer("dark_grey", _union(chips), c.hgt(0.8), taper=25, name="chips"),
        Layer("dark_grey", _rect(-b / 2, y0 - b / 2, b / 2, y0 + b / 2), solids=[shift * iron], name="weight"),
        Layer("white", None, solids=[shift * Part(letters.wrapped)], name="letters"),
    ])


# --- Large 3D shapes: sea waves, a dune, a mountain, a lightning bolt ---

def _lofted_ridge(xs, profile) -> Part:
    """A ridge running along x: the (y, z) polygon profile(x) (always the same number of
    points) at every x in xs, joined by flat faces."""
    sections = [Plane.YZ.offset(float(x)) * Polygon(*[(float(y), float(z)) for y, z in profile(x)], align=None) for x in xs]
    return Part(loft(sections, ruled=True).wrapped)


def _clip_to_tile(c: Ctx, part, top: float) -> Part:
    """`part` cut off at the tile's outline (up to `top`, from 2 mm below the top face)."""
    return Part((part & Pos(0, 0, -2) * extrude(c.outline, amount=top + 3)).wrapped)


def _sea(c: Ctx) -> Design:
    """Rolling sea: big waves across the tile, a gentle back and a steep front, with white
    foam on the highest crests and small ripples in the troughs. The waves repeat from tile
    to tile in both directions."""
    n = max(2, round(c.h / (13 * c.k)))
    pitch = c.h / n
    height = c.hgt(3.5)
    back, front = 0.5 * pitch, 0.35 * pitch
    xs = np.linspace(-c.w / 2 - 1, c.w / 2 + 1, 25)
    ridges, feet = [], []
    for j in range(n):
        yc = -c.h / 2 + front + j * pitch  # the crest; the steep front faces -y (the viewer)
        m, phase, shift = c.rng.choice((1, 2)), c.rng.uniform(0, 2 * math.pi), c.rng.uniform(0, 2 * math.pi)

        def profile(x, yc=yc, m=m, phase=phase, shift=shift):
            h = height * (1 + 0.28 * math.cos(2 * math.pi * m * x / c.w + phase))
            y0 = yc + 0.03 * pitch * math.sin(2 * math.pi * x / c.w + shift)
            s = np.linspace(0, 1, 9)
            rise = [(y0 + back * (1 - t), h * (0.5 - 0.5 * math.cos(math.pi * t))) for t in s]  # gentle back
            fall = [(y0 - front * t, h * (1 - t) ** 1.6) for t in s[1:]]  # steep front
            return [(y0 + back, -0.4)] + rise + fall + [(y0 - front, -0.4)]
        ridges.append(_clip_to_tile(c, _lofted_ridge(xs, profile), 2 * height))
        ends = np.array([(profile(x)[0][0], profile(x)[-1][0]) for x in xs])
        feet.append(_poly(np.vstack([np.column_stack([xs, ends[:, 1] - 0.2]), np.column_stack([xs, ends[:, 0] + 0.2])[::-1]])))

    def crest(r):  # the foam: the part above 1.08 * height, if any (none where the tile cuts a wave low)
        top = r & Pos(-c.w, -c.h, 1.08 * height) * Box(2 * c.w, 2 * c.h, 2 * height, align=Align.MIN)
        try:
            return Part(top.wrapped)
        except AssertionError:  # an empty result
            return Part()
    caps = [crest(r) for r in ridges]
    waves = [Part((r - cap).wrapped) if cap.solids() else r for r, cap in zip(ridges, caps)]
    caps = [cap for cap in caps if cap.solids()]
    # Ripples and a few foam flecks in the flat troughs between the waves.
    ripples, flecks = [], []
    for j in range(n):
        y = -c.h / 2 + j * pitch + back + front + 0.075 * pitch  # middle of the trough after wave j
        if not -c.h / 2 < y < c.h / 2:
            continue
        x = np.linspace(-c.w / 2 - 2, c.w / 2 + 2, 60)
        ripples.append(_stroke(np.column_stack([x, y + 0.25 * c.k * np.sin(2 * math.pi * 3 * x / c.w + j)]), 0.8))
    ripples = _union(ripples)
    ripples = _sk(ripples - _union(feet)) if ripples is not None else None  # in the troughs only
    return Design("blue", [Layer("light_blue", ripples, c.hgt(0.4)),
                           Layer("blue", None, solids=waves),
                           Layer("white", None, solids=caps, name="foam")])


def _dune(c: Ctx) -> Design:
    """A sand dune across the tile: a long, gentle windward slope with wind ripples and a sharp
    crest above a steep slip face; pebbles and a shell on the flat sand. The dune continues on
    the tiles to the left and right."""
    height = max(1.5, 6 * c.k)
    windward, slip = 3.4 * height, height / math.tan(math.radians(32))
    amp = 0.06 * c.h
    yc0 = (windward - slip) / 2 * 0.9 + c.cy
    ph1, ph2 = c.rng.uniform(0, 2 * math.pi), c.rng.uniform(0, 2 * math.pi)
    xs = np.linspace(-c.w / 2 - 1, c.w / 2 + 1, 25)

    def crest(x):
        return (yc0 + amp * math.sin(2 * math.pi * x / c.w + ph1),
                height * (1 + 0.12 * math.cos(4 * math.pi * x / c.w + ph2)))

    def profile(x):
        yc, h = crest(x)
        s = np.linspace(0, 1, 12)
        rise = [(yc - windward * (1 - t), h * (3 * t * t - 2 * t ** 3) ** 0.85) for t in s]
        fall = [(yc + slip * h / height * t, h * (1 - t) ** 1.15) for t in s[1:5:1]] + [(yc + slip * h / height, 0.0)]
        return [(yc - windward, -0.4)] + rise + fall + [(yc + slip * h / height, -0.4)]
    dune = _clip_to_tile(c, _lofted_ridge(xs, profile), 2 * height)
    # Wind ripples across the windward slope, following the surface; none on the slip face,
    # nor on the flat sand (its pebbles and shell stand there).
    crest_pts = np.array([crest(x) for x in xs])
    foot = _sk(_poly(np.vstack([np.column_stack([xs, crest_pts[:, 0] - windward - 1]),
                                np.column_stack([xs, crest_pts[:, 0] + slip * crest_pts[:, 1] / height + 1])[::-1]])))
    slip_face = _poly(np.vstack([np.column_stack([xs, crest_pts[:, 0] - 0.3]),
                                 np.column_stack([xs, crest_pts[:, 0] + slip * crest_pts[:, 1] / height + 0.6])[::-1]]))
    pitch = 3.6 * c.k
    xr = np.linspace(-c.w / 2 - 2, c.w / 2 + 2, 70)
    ripples = [_stroke(np.column_stack([xr, y0 + 0.6 * c.k * np.sin(2 * math.pi * 2 * xr / c.w + 0.9 * j)]), c.line(1.0))
               for j, y0 in enumerate(np.arange(-c.h / 2, c.h / 2 + pitch, pitch))]
    ripples = _sk(_sk(_sk(_union(ripples) - slip_face) & foot) & c.outline)
    lift = c.hgt(0.5)
    ground = dune + Pos(0, 0, -1) * extrude(_rect(-c.w, -c.h, c.w, c.h), amount=1)
    skin = Part((((Pos(0, 0, lift) * ground) & (Pos(0, 0, -1) * extrude(ripples, amount=3 * height))) - ground).wrapped)
    ys = crest_pts[:, 0]
    keep_out = [(x, y, 0.6 * windward) for x, y in zip(xs[::3], ys[::3] - 0.3 * windward)]
    keep_out += [(x, y, 0.5 * slip + 1) for x, y in zip(xs[::3], ys[::3] + 0.5 * slip)]
    dots = [_circle(x, y, r) for x, y, r in c.scatter(int(c.area / 200), 0.6, 0.9 * max(1, c.k), 1.0, avoid=keep_out)]
    shells, ribs = [], []
    for x, y, r in c.scatter(1, 2.4 * c.k, 3.0 * c.k, 2.0, avoid=keep_out):
        s, rb = _shell(x, y, r, c.rng.uniform(0, 360))
        shells.append(s)
        ribs += rb
    off = lambda sk: _sk(sk - foot) if sk is not None else None  # flat sand only
    return Design("sand", [Layer("sand", None, solids=[dune]),
                           Layer("tan", None, solids=[skin] if skin.solids() else [], name="ripples"),
                           Layer("tan", off(_union(dots)), c.hgt(0.5), taper=30, name="dots"),
                           Layer("white", off(_union(shells)), c.hgt(0.9), taper=15, name="shells"),
                           Layer("white", off(_union(ribs)), c.hgt(0.5), name="shells")])


def _peak(c: Ctx, x0: float, y0: float, radius: float, height: float, below: float) -> Part:
    """A rocky peak: irregular polygons, each inside the one below, joined by flat faces;
    standing on the top face and reaching `below` into the tile."""
    n, levels = 13, 7
    angles = np.linspace(0, 2 * math.pi, n, endpoint=False) + c.rng.uniform(0, 1)
    prev = None
    sections = []
    for i in range(levels + 1):
        t = i / levels
        base = radius * max(0.04, (1 - t) ** 1.25)
        r = np.array([base * c.rng.uniform(0.72, 1.08) for _ in range(n)])
        if prev is not None:
            r = np.minimum(r, 0.94 * prev)  # every level inside the one below: no overhangs
        prev = r
        z = height * t
        pts = [(x0 + rr * math.cos(a), y0 + rr * math.sin(a)) for rr, a in zip(r, angles)]
        if i == 0:
            sections.append(Plane.XY.offset(-below) * Polygon(*pts, align=None))
        sections.append(Plane.XY.offset(z) * Polygon(*pts, align=None))
    return Part(loft(sections, ruled=True).wrapped)


def _mountain(c: Ctx) -> Design:
    """A rocky mountain with a snowy top and a lower second peak, on grassland with tufts and
    boulders."""
    depth = c.p.inlay_depth
    big_r, big_h = 0.6 * c.inr, 0.95 * c.inr
    x1, y1 = -0.12 * c.inr, c.cy + 0.06 * c.inr
    x2, y2 = x1 + 0.62 * c.inr, y1 - 0.3 * c.inr
    rock = _peak(c, x1, y1, big_r, big_h, depth) + _peak(c, x2, y2, 0.42 * c.inr, 0.55 * big_h, depth)
    rock = _clip_to_tile(c, rock, big_h + 1)
    snow = Part((rock & Pos(-c.w, -c.h, 0.66 * big_h) * Box(2 * c.w, 2 * c.h, big_h, align=Align.MIN)).wrapped)
    rock = Part((rock - snow).wrapped)
    keep_out = [(x1, y1, big_r + 0.8), (x2, y2, 0.42 * c.inr + 0.8)]
    tufts = [_blob(x, y, r, c.rng, 8, 0.3) for x, y, r in c.scatter(int(c.area / 110), 0.9 * c.k, 1.6 * c.k, 1.2, avoid=keep_out)]
    boulders = [_blob(x, y, r, c.rng, 7, 0.25) for x, y, r in c.scatter(max(2, int(c.area / 500)), 1.2 * c.k, 2.0 * c.k, 1.5,
                                                                           avoid=keep_out)]
    return Design("green", [Layer("dark_green", _union(tufts), c.hgt(0.6), taper=25),
                            Layer("grey", _union(boulders), c.hgt(1.2), taper=30, name="boulders"),
                            Layer("grey", None, solids=[rock], name="mountain"),
                            Layer("white", None, solids=[snow] if snow.solids() else [], name="snow")])


def _thunderstorm(c: Ctx) -> Design:
    """A lightning bolt standing on the wet ground where it strikes, with a scorch mark round
    it; slanting rain and puddles with splash rings."""
    h = 0.95 * c.inr
    sink = min(0.6, c.p.thickness - 1.0)
    # The bolt in its own plane (u across, z up), as fractions of its height. Every underside
    # slopes at least 34 degrees from horizontal, so it prints standing.
    shape = [(-0.02, 0.0), (0.05, 0.0), (0.30, 0.45), (0.12, 0.47), (0.36, 1.0), (0.10, 1.0), (-0.08, 0.62), (0.0, 0.50)]
    du = -0.14  # centre the bolt over its foot
    profile = [((u + du) * h, z * h) for u, z in shape]
    # Sunk straight down from its foot, so at the top face it is exactly the foot.
    profile = [(profile[0][0], -sink), (profile[1][0], -sink)] + profile[1:] + [profile[0]]
    thick = max(2.4, 2.4 * c.k)
    bx, by = 0.0, c.cy
    bolt = _fin(profile, thick, 0, bx, by)
    # Where the bolt strikes: its foot, a small rectangle in the middle of the scorch mark. The
    # foot is an inlay of its own in yellow, so the black meets the bolt with no ground between.
    foot = _rect(bx + (-0.02 + du) * h, by - thick / 2, bx + (0.05 + du) * h, by + thick / 2)
    sx, sy = bx + (0.015 + du) * h, by
    foot_r = 4.5 * c.k
    a = np.radians(np.linspace(0, 360, 16, endpoint=False) + c.rng.uniform(0, 20))
    rr = foot_r * np.array([c.rng.uniform(1.0, 1.6) if i % 2 == 0 else c.rng.uniform(0.45, 0.6) for i in range(16)])
    scorch = _poly(np.column_stack([sx + rr * np.cos(a), sy + rr * np.sin(a)]))
    avoid = [(sx, sy, 1.6 * foot_r)]
    puddle_xy = c.scatter(max(1, int(c.area / 700)), 3.5 * c.k, 5.0 * c.k, 3.0, avoid=avoid)
    puddles = [_blob(x, y, r, c.rng, 12, 0.15) for x, y, r in puddle_xy]
    rings = []
    for x, y, r in puddle_xy:
        for q in (0.35, 0.7):
            a0 = c.rng.uniform(0, 360)
            rings += [_arc(x, y, q * r, MIN_LINE, a0, a0 + 150), _arc(x, y, q * r, MIN_LINE, a0 + 190, a0 + 330)]
    streaks = []
    pitch = 4.2 * c.k
    for x, y in c.grid(pitch, pitch * 1.4, stagger=True, jitter=1.0 * c.k):
        if (c.inside(x, y, 2.5 * c.k) and math.hypot(x - sx, y - sy) > 1.7 * foot_r
                and all(math.hypot(x - px, y - py) > pr + 2.5 * c.k for px, py, pr in puddle_xy)):
            d = _rotate(np.array([[0.0, -2.0 * c.k], [0.0, 2.0 * c.k]]), 25) + (x, y)
            streaks.append(_polyline(d, MIN_LINE))
    sunk = c.hgt(0.6)
    return Design("dark_grey", [Layer("dark_grey", _union(puddles), height=-sunk),
                                Layer("light_blue", _union(rings), height=-sunk + 0.3, name="ripples"),
                                Layer("light_blue", _union(streaks), c.hgt(0.6), name="rain"),
                                Layer("black", scorch),
                                Layer("yellow", foot, solids=[bolt])])


def _laser(c: Ctx) -> Design:
    """A horizontal laser: a steel emitter with a black lens on its right face and a red beam
    running from the lens across the tile."""
    y0 = c.cy
    x0 = -c.w / 2 + 2.5 * c.k
    x1 = x0 + 6 * c.k
    body = _rect(x0, y0 - 4.5 * c.k, x1, y0 + 4.5 * c.k)
    lens = _rect(x1 - 1.4 * c.k, y0 - 1.8 * c.k, x1, y0 + 1.8 * c.k)
    beam = _rect(x1, y0 - c.line(1.6) / 2, c.w / 2 + 1, y0 + c.line(1.6) / 2)  # to the edge (clipped to the tile)
    return Design("dark_grey", [Layer("steel", body, c.hgt(4.0)),
                                Layer("black", lens, c.hgt(4.0)),
                                Layer("red", beam, c.hgt(0.8))])


def _mirror(c: Ctx) -> Design:
    """An upright steel mirror standing along the diagonal."""
    sink = min(0.6, c.p.thickness - 1.0)
    thick = max(2.4, 2.4 * c.k)  # twice as thick as before, so it does not break when printed
    height = c.hgt(14.0)  # twice as high as before
    d = np.array([1.0, 1.0]) / math.sqrt(2)  # along the diagonal
    length = 2.1 * c.inr  # half as long again as before
    # Shorter when the tile is narrow, so that both ends of the mirror stay on the tile.
    while length > 2 and not all(c.inside(*(sg * length / 2 * d), 1.0) for sg in (-1, 1)):
        length -= 1
    profile = [(-length / 2, -sink), (length / 2, -sink), (length / 2, height), (-length / 2, height)]
    plate = _fin(profile, thick, 45, 0.0, c.cy)
    return Design("dark_grey", [Layer("steel", None, solids=[plate])])


# A real mirror: a laser-cut acrylic disc standing in a slotted cradle (mirror_holder).
MIRROR_DIAMETER = 40.0  # mm, the acrylic disc
MIRROR_THICKNESS = 3.0  # mm
MIRROR_GAP = 0.15  # mm on each side of the disc in the slot
# The crush ribs' height is a setting (TileParams.mirror_rib): 0.32 mm squeezes the disc 0.17 mm each side (0.25 was loose).
MIRROR_CRADLE = (38.0, 10.0, 7.0)  # mm: length (along the diagonal), width, height above the tile
BEAM_HEIGHT = MIRROR_DIAMETER / 2  # mm above the tile's top: the disc's centre, where a laser should aim
# The handle: an upright bar behind the disc's middle, its flat face against the disc's back,
# to move the tile without touching the mirror or hiding the tags (its height is a setting,
# TileParams.mirror_handle).
MIRROR_ANGLE = 135  # degrees: the cradle along the diagonal from (-x, +y) to (+x, -y), the handle to -x, -y, so the mirror faces +X and +Y
MIRROR_DOT = (2.0, 1.0)  # mm: radius and depth of the red (+X) and green (+Y) half discs in the tile's side walls (as on an AprilTag cube)
MIRROR_CAP = 10.0  # mm, the handle's top in two colours, the upper half TileParams.mirror_colour, the lower mirror_colour2; not below the cradle's top
MIRROR_HANDLE = (8.0, 12.0, 1.5)  # mm: width (along the cradle), thickness (out from the disc), rounding of its outer edges
# A wafer, the target of the toy EUV machine: a printed disc as large as the acrylic one (so it fits
# the same slot), white with a grid of dies inlaid in grey on its front, a notch at the top; it
# stands in a holder like the mirror's, its cradle along Y, so it faces +X (wafer_holder).
MIRROR_TYPES = ("mirror_holder", "mask_holder", "wafer_holder")  # the holders with the disc's slot, handle and axis dots
WAFER_ANGLE = 90  # degrees: the cradle along Y, the handle to -X, so the wafer faces +X
WAFER_DIES = (5.0, 0.5, 0.4, 18.0)  # mm: the die grid's pitch, its lines' width, their depth (inlay), the radius complete dies stay within
WAFER_NOTCH = 1.0  # mm, the depth of the 90 degree V notch at the wafer's top


# Sets: several types in one print (build_tiles lays them out), with their own handle colours.
SET_TYPES = ("laser_set",)
LASER_SET_MIRRORS = (("blue", "blue"), ("red", "red"), ("green", "green"), ("orange", "orange"), ("yellow", "yellow"))  # the five mirrors' handle tops (upper, lower band)
LASER_SET_MASK = ("black", "black")
LASER_SET_WAFER = ("dark_grey", "dark_grey")
# With tag_cubes, each holder stands on an AprilTag cube (tag16h5) with these ids, so a camera
# can track it: the laser 0, the wafer 1, the reticle (mask) 2, the five mirrors 3 to 7.
LASER_SET_TAGS = {"laser_holder": 0, "wafer_holder": 1, "mask_holder": 2, "mirror_holder": (3, 4, 5, 6, 7)}


def _code_text(code: tuple[str, str]) -> str:
    """A handle's colour code in words: "blue" or "blue over red"."""
    upper, lower = (c.replace("_", " ") for c in code)
    return upper if upper == lower else f"{upper} over {lower}"


def _set_build(c: Ctx) -> Design:
    raise ValueError("A set is made of its members (set_members), not as one tile.")


def set_members(p: TileParams) -> list[TileParams]:
    """The tiles of a set (p.tile_type in SET_TYPES), one each, with p's other settings; in
    print order: the mask holder, the laser holder and the wafer holder, then the mirrors. With
    p.tag_cubes each one is a block with its tag (LASER_SET_TAGS) on the cube in its lower part,
    as high as a cube with the tile on top in a connector (cube_block_height), so the beam is as high."""
    one = replace(p, count=1, tag_cubes=False, tag_id=-1)
    members = ([replace(one, tile_type="mask_holder", mirror_colour=LASER_SET_MASK[0], mirror_colour2=LASER_SET_MASK[1]),
                replace(one, tile_type="laser_holder"),
                replace(one, tile_type="wafer_holder", mirror_colour=LASER_SET_WAFER[0], mirror_colour2=LASER_SET_WAFER[1])]
               + [replace(one, tile_type="mirror_holder", mirror_colour=a, mirror_colour2=b) for a, b in LASER_SET_MIRRORS])
    if p.tag_cubes:
        mirror_ids = iter(LASER_SET_TAGS["mirror_holder"])
        members = [replace(m, thickness=cube_block_height(p), tag_id=next(mirror_ids) if m.tile_type == "mirror_holder" else LASER_SET_TAGS[m.tile_type])
                   for m in members]
    return members


def cube_block_height(p: TileParams) -> float:
    """The height of a holder on an AprilTag cube: the cube (p.size) with the tile (p.thickness) on
    top of it in a connector, whose stop lies between them (CONNECTOR_STOP_HEIGHT), so the tile's
    top, and the beam, are as high as with a separate cube, connector and tile."""
    return round(p.size + CONNECTOR_STOP_HEIGHT + p.thickness, 3)


def _design(c: Ctx) -> Design:
    """The tile's design; on an AprilTag cube (tag_id >= 0) all white (so the tags have their white
    margin), with the tag on the four side faces (turned a quarter turn more on each, so a camera
    can tell them apart), the id on the bottom with red (+X) and green (+Y) arrows, as the AprilTag
    cube page makes by default (apriltag_cube_app.side_tag_inlays); the holder's red and green dots
    are the cube's edge dots. The tag is on the cube (p.size) at the bottom of the block; above it the
    block goes on in white up to the top (cube_block_height)."""
    design = TILE_TYPES[c.p.tile_type].build(c)
    if c.p.tag_id < 0:
        return design
    from apriltag_cube_app.apriltag_cube_model import side_tag_inlays
    design.base = "white"
    size = c.p.size
    black, arrows = side_tag_inlays(c.p.tag_id, size)
    place = Pos(0, c.cy, size / 2)
    edge = [("black", Part((place * black).wrapped), "tag")]
    dots = {e[0]: e[1] for e in design.edge if len(e) > 2 and e[2] == "dot"}
    for colour, arrow in zip(("red", "green"), arrows):
        arrow = Part((place * arrow).wrapped)
        if colour in dots:  # the arrow ends at the dot: no volume in both
            arrow = Part((arrow - dots[colour]).wrapped)
        edge.append((colour, arrow, "dot"))
    design.edge = design.edge + edge
    return design


SET_ROWS = (3, 5)  # members per row of the print: the mask, laser and wafer holders, then the mirrors


def _holder_angle(tile_type: str) -> float:
    """The holder's cradle direction: along the diagonal for the mirror and mask holders (the
    mirror faces +X and +Y), along Y for the wafer holder (the wafer faces +X)."""
    return WAFER_ANGLE if tile_type == "wafer_holder" else MIRROR_ANGLE


def _wafer() -> tuple[Part, Part]:
    """The wafer as printed, face down (front on the bed at z = 0, the notch towards +Y): the
    white disc and the grey die lines inlaid in its front, WAFER_DIES[2] deep. Only complete dies
    (within WAFER_DIES[3] of the centre) are drawn, one centred on the disc's centre (where the
    beam aims)."""
    pitch, line, depth, r_in = WAFER_DIES
    r, t = MIRROR_DIAMETER / 2, MIRROR_THICKNESS
    disc = Cylinder(r, t, align=(Align.CENTER, Align.CENTER, Align.MIN))
    notch = Pos(0, r, 0) * extrude(Polygon((0, -WAFER_NOTCH), (WAFER_NOTCH, 0.01), (-WAFER_NOTCH, 0.01), align=None), amount=t)
    disc = disc - notch
    n = int(r_in // pitch) + 1
    cells, dies = [], []
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            x, y = i * pitch, j * pitch
            if math.hypot(abs(x) + pitch / 2, abs(y) + pitch / 2) <= r_in:
                cells.append(_box(x - pitch / 2 - line / 2, x + pitch / 2 + line / 2, y - pitch / 2 - line / 2, y + pitch / 2 + line / 2, 0, depth))
                dies.append(_box(x - pitch / 2 + line / 2, x + pitch / 2 - line / 2, y - pitch / 2 + line / 2, y + pitch / 2 - line / 2, -1, depth + 1))
    area = Part(cells[0].fuse(*cells[1:]).wrapped)
    lines = Part((area - dies).wrapped)
    return Part((disc - lines).wrapped), lines


def _wafer_standing() -> Location:
    """From the printed wafer (_wafer) to the wafer standing in its slot, in the cradle's frame:
    its front facing -y (as the mirror's), the notch up, its centre BEAM_HEIGHT up."""
    return Pos(0, -MIRROR_THICKNESS / 2, BEAM_HEIGHT) * Rot(0, 0, 180) * Rot(90, 0, 0)
# (deep enough to pinch at the top: by default it is no higher than the disc, 40 mm, so it
# hides no tags of pieces behind it)


# A mask, like an EUV reticle: a black plate with holes on a grid, standing against the front of
# a mirror (the acrylic disc) in a longer cradle (mask_holder), held there by the slot's front
# wall (the rim), so a beam is reflected where the mask has a hole and blocked elsewhere;
# printed flat beside the tile.
MASK = (40.0, 40.0)  # mm: width, height (the thickness is a setting, TileParams.mask_thickness)
MASK_AREA = (35.0, 6.0, 38.0)  # mm: the hole pattern's width, its lowest and highest point above the mask's bottom (above the rim)
MASK_MAX_GRID = (15, 13)  # columns, rows at most
MASK_CRADLE = (45.0, 2.0, 10.0)  # mm: the mask holder's cradle length, its ends' 45 degree slope, its height above the tile
MASK_TOP = (1.5, 2.0)  # mm: the mask's thick top edge, out from its front face, high (MASK_AREA ends below it)
MASK_KEY = (1.0, 0.7, 0.3)  # mm: the ledge on the mask's front just above the rim: out from the face, high, gap to the rim
MASK_LIFT = 5.0  # mm, the mask's bottom above the tile's top: below it the disc's slot is whole, so the disc is clamped also without a mask


def _plate_spec(c: Ctx) -> float:
    """The holder's cradle length."""
    return MASK_CRADLE[0] if c.p.tile_type == "mask_holder" else MIRROR_CRADLE[0]


def _cradle_height(tile_type: str) -> float:
    """The holder's cradle height above the tile's top."""
    return MASK_CRADLE[2] if tile_type == "mask_holder" else MIRROR_CRADLE[2]


def _mask_y(p: TileParams) -> float:
    """The mask's mid-plane in the cradle's frame (against the mirror's front, at -y)."""
    return -(MIRROR_THICKNESS / 2 + p.mask_thickness / 2)


def _mask_pitch(p: TileParams) -> float:
    """The grid's cell size: square cells, as large as fit in MASK_AREA with the centre row
    (_mask_centre_row) at the disc's centre."""
    w, z0, z1 = MASK_AREA
    zc = BEAM_HEIGHT - MASK_LIFT  # the disc's centre above the mask's bottom
    below = _mask_centre_row(p)
    above = p.mask_rows - 1 - below
    return min(w / p.mask_columns, (zc - z0) / (below + 0.5), (z1 - zc) / (above + 0.5))


def _mask_centre_row(p: TileParams) -> int:
    """The row (from the bottom) centred on the disc: the middle one, or with an even number of
    rows the one below the middle."""
    return (p.mask_rows - 1) // 2


def _mirror_cradle_corners(c: Ctx) -> np.ndarray:
    """The cradle's footprint corners (it stands along the diagonal through (0, c.cy))."""
    length = _plate_spec(c)
    width = MIRROR_CRADLE[1]
    box = [[-length / 2, -width / 2], [length / 2, -width / 2], [length / 2, width / 2], [-length / 2, width / 2]]
    if c.p.mirror_handle > 0:  # the handle reaches out beyond the cradle's side
        w, t, _ = MIRROR_HANDLE
        face = MIRROR_THICKNESS / 2 + MIRROR_GAP
        box += [[-w / 2, face + t], [w / 2, face + t]]
    return _rotate(np.array(box), _holder_angle(c.p.tile_type)) + (0.0, c.cy)


def _mirror_holder(c: Ctx) -> Design:
    """A cradle along the diagonal with a slot that holds a real mirror upright: a laser-cut
    acrylic disc (MIRROR_DIAMETER x MIRROR_THICKNESS) pressed in (crush ribs grip it) or glued.
    The slot's floor is the tile's top, so the disc's centre (where a beam should hit it) is
    BEAM_HEIGHT above the top; the disc's mid-plane passes through the tile's centre. No beam is
    drawn: a laser can come from any direction. The mask holder (mask_holder) has a longer
    cradle whose slot is widened at the front by a straight one for a mask (MASK) with holes: the
    mask stands against the disc's face, the slot's front wall (the rim) holds it there, so the
    mirror reflects a beam only through the holes; its masks are printed beside the tile."""
    mask = c.p.tile_type == "mask_holder"
    length = _plate_spec(c)
    width, height = MIRROR_CRADLE[1], _cradle_height(c.p.tile_type)
    sink = min(0.6, c.p.thickness - 1.0)
    end = MASK_CRADLE[1] if mask else 3.0  # the cradle's ends slope 45 degrees down from the top this far
    profile = [(-length / 2, -sink), (length / 2, -sink), (length / 2, height - end), (length / 2 - end, height),
               (-length / 2 + end, height), (-length / 2, height - end)]
    cradle = _fin(profile, width, 0, 0.0, 0.0)
    gap = MIRROR_THICKNESS / 2 + MIRROR_GAP
    # The disc's slot: its outline, a little larger, with its centre lowered so it ends on a
    # flat floor at the top (the disc rests on it, BEAM_HEIGHT up), MIRROR_GAP wider each side.
    r = MIRROR_DIAMETER / 2 + MIRROR_GAP
    zc = MIRROR_DIAMETER / 2 - MIRROR_GAP  # the disc, centred BEAM_HEIGHT up, touches the arc at its bottom
    slot = Pos(0, 0, zc) * Cylinder(r, 2 * gap, rotation=(90, 0, 0))
    slot = slot - Pos(0, 0, -50) * Box(200, 200, 100)  # nothing below the floor
    # Crush ribs: vertical half-round ridges on the slot's walls, two on one side and one on
    # the other, with a pointed top that guides the plate in.
    rib_r = 0.5
    rib = c.p.mirror_rib
    if rib > 0:
        # In the mask holder all three end below the mask's floor (the front one's lead-in must, the
        # back ones as high, so the disc is gripped evenly and does not tilt).
        top = MASK_LIFT - rib_r if mask else height - 1.2
        slot = slot - [Pos(u, wall + math.copysign(rib_r - rib, wall), 0) * _rib(rib_r, top)
                       for u, wall in ((-9.0, gap), (9.0, gap), (0.0, -gap))]
    if mask:
        # The mask's straight slot from the disc's face to the rim, mask_clearance beyond the mask,
        # its floor MASK_LIFT up (below it the disc's front rib still clamps the disc), open at
        # both ends of the cradle so the mask slides left and right; no ribs: it slides in and out.
        # The rim's top edge is chamfered 1 mm (45 degrees) to guide it in.
        play = c.p.mask_clearance
        front = -(MIRROR_THICKNESS / 2 + c.p.mask_thickness + play)
        half = 100.0  # through both ends
        lead = 1.0
        chamfer = extrude(Plane.YZ * Polygon((front + 0.01, height - lead), (front - lead, height), (front - lead, height + 1),
                                             (front + 0.01, height + 1), align=None), amount=half, both=True)
        slot = slot + _box(-half, half, front, -MIRROR_THICKNESS / 2, MASK_LIFT, 100.0) + chamfer
    holder = cradle - slot
    layers = []
    place = Pos(0, c.cy, 0) * Rot(0, 0, _holder_angle(c.p.tile_type))
    if c.p.mirror_handle > 0:
        handle = _mirror_handle(gap, -sink, c.p.mirror_handle)
        z_cap = max(c.p.mirror_handle - MIRROR_CAP, height)
        above = Pos(0, 0, z_cap) * Box(100, 100, 200, align=(Align.CENTER, Align.CENTER, Align.MIN))
        holder = holder + (handle - above)
        # The top in two bands, a colour code: the upper half mirror_colour, the lower mirror_colour2.
        z_mid = (z_cap + c.p.mirror_handle) / 2
        upper = Pos(0, 0, z_mid) * Box(100, 100, 200, align=(Align.CENTER, Align.CENTER, Align.MIN))
        top = handle & above
        bands = [(c.p.mirror_colour, top & upper), (c.p.mirror_colour2, top - upper)]
        if c.p.mirror_colour == c.p.mirror_colour2:
            bands = [(c.p.mirror_colour, top)]
        for colour, band in bands:
            layers.append(Layer(colour, None, solids=[place * Part(band.wrapped)], name="handle", apart=True))
    loose = []
    if mask:  # the example masks, printed flat in a row beside the tile (+Y)
        y_row = float(outline_points(c.p)[:, 1].max()) + GRID_SPACING + MASK[1] / 2
        n = c.p.mask_count
        for k in range(n):
            x = (k - (n - 1) / 2) * (MASK[0] + GRID_SPACING)
            part = Rot(-90, 0, 0) * Pos(0, 0, -MASK[1] / 2) * _mask(c.p, c.rng)  # back face (+Y) on the bed, the keys up
            loose.append(("black", Part((Pos(x, y_row, -part.bounding_box().min.Z) * part).wrapped), "mask"))
    if c.p.tile_type == "wafer_holder":  # the wafer, printed face down beside the tile (+Y)
        y_row = float(outline_points(c.p)[:, 1].max()) + GRID_SPACING + MIRROR_DIAMETER / 2
        disc, lines = _wafer()
        loose += [("white", Part((Pos(0, y_row, 0) * disc).wrapped), "wafer"), ("grey", Part((Pos(0, y_row, 0) * lines).wrapped), "dies")]
    return Design("dark_grey", [Layer("steel", None, solids=[place * Part(holder.wrapped)])] + layers, edge=_axis_dots(c),
                  loose=loose)


def _mask(p: TileParams, rng) -> Part:
    """A mask standing upright as in its slot (local frame: width along X, centred; height along
    Z from 0; mid-plane y = 0): a plate with a random pattern of square holes (each cell solid with chance mask_fill) on a grid of
    mask_columns x mask_rows cells (mask_bar between them), centred across, its centre row
    (_mask_centre_row) at the disc's centre, most of that row's neighbouring cells differing (one a hole, one
    solid), so the reflected dot flashes as the mask slides; at least one hole."""
    w, h, t = MASK[0], MASK[1], p.mask_thickness
    cols, rows = p.mask_columns, p.mask_rows
    cell = _mask_pitch(p)
    hole = cell - p.mask_bar
    zc, i_c = BEAM_HEIGHT - MASK_LIFT, _mask_centre_row(p)
    plate = _box(-w / 2, w / 2, -t / 2, t / 2, 0.0, h)
    grid = [[rng.random() >= p.mask_fill for _ in range(cols)] for _ in range(rows)]  # True: a hole
    # The centre row (where the beam hits) changes often along its length, so sliding the mask
    # makes the dot flash: most of its pairs of neighbouring cells differ. Drawn again until they
    # do; if the chance of a solid cell hardly allows it, alternating cells.
    def lively(row: list[bool]) -> bool:
        return 2 * sum(a != b for a, b in zip(row, row[1:])) > len(row) - 1

    if cols > 1:
        for _ in range(200):
            if lively(grid[i_c]):
                break
            grid[i_c] = [rng.random() >= p.mask_fill for _ in range(cols)]
        else:
            first = rng.random() < 0.5
            grid[i_c] = [first ^ (j % 2 == 1) for j in range(cols)]
    picks = [(i, j) for i in range(rows) for j in range(cols) if grid[i][j]] or [(rows // 2, cols // 2)]
    holes = []
    for i, j in picks:
        x = (j - (cols - 1) / 2) * cell
        z = zc + (i - i_c) * cell
        holes.append(_box(x - hole / 2, x + hole / 2, -t, t, z - hole / 2, z + hole / 2))
    tool = Part(holes[0].fuse(*holes[1:]).wrapped) if len(holes) > 1 else holes[0]
    # Keys, so it only goes in one way round (the grid would be off otherwise), both on the
    # front face (it prints back face down): a thick top edge, which in any other way up than
    # upright would have to go down into the slot, and a ledge just above the rim, which with the
    # mask turned front to back would be between it and the disc. Turned 90 degrees, both run
    # down into the slot.
    rim = MASK_CRADLE[2] - MASK_LIFT
    top = _box(-w / 2, w / 2, -t / 2 - MASK_TOP[0], t / 2, h - MASK_TOP[1], h)
    key = _box(-w / 2, w / 2, -t / 2 - MASK_KEY[0], t / 2, rim + MASK_KEY[2], rim + MASK_KEY[2] + MASK_KEY[1])
    return Part((plate - tool + top + key).wrapped)


def _axis_dots(c: Ctx) -> list:
    """A red (+X) and a green (+Y) half disc in the tile's side wall at its bottom edge, where
    the axes through the mirror's centre leave the tile (like an AprilTag cube's edge dots), to
    line the tile up with a cube: MIRROR_DOT deep into the wall."""
    r, depth = MIRROR_DOT
    rim = _sk(c.outline - offset(c.outline, -depth, kind=Kind.INTERSECTION))
    ring = extrude(rim, amount=c.p.thickness)
    out = []
    for colour, angle in (("red", 0), ("green", 90)):
        ray = Pos(0, c.cy, 0) * Rot(0, 0, angle) * Rot(0, 90, 0) * Cylinder(r, 1000, align=(Align.CENTER, Align.CENTER, Align.MIN))
        out.append((colour, Part((ring & ray).wrapped), "dot"))
    return out


def _mirror_handle(face: float, bottom: float, top: float) -> Part:
    """The handle: a bar from `bottom` to `top`, its flat face at y = face (the slot's wall,
    against the disc's back), rounded on its outer edges and along its top."""
    w, t, r = MIRROR_HANDLE
    section = RectangleRounded(w, t, r) + Pos(0, -t / 4) * Rectangle(w, t / 2)  # square corners on the disc's side
    bar = Pos(0, face + t / 2, bottom) * extrude(section, amount=top - bottom)
    try:
        bar = fillet(bar.edges().group_by(Axis.Z)[-1], 1.0)
    except Exception:  # noqa: BLE001 - the rounded top is cosmetic
        pass
    return bar


def _rib(r: float, top: float) -> Part:
    """A vertical round rib from below the floor up to `top`, ending in a cone (a lead-in)."""
    body = Pos(0, 0, -1) * Cylinder(r, top + 1, align=(Align.CENTER, Align.CENTER, Align.MIN))
    tip = Pos(0, 0, top) * extrude(Circle(r), amount=r * 0.99, taper=45)
    return Part((body + tip).wrapped)


# A real laser: a 6 mm laser module, a CR2032 cell and a Cherry MX switch in a housing (laser_holder).
LASER_DIAMETER = 6.0  # mm, the brass module
LASER_LENGTH = 12.2  # mm, the module without its control circuit
LASER_GROOVE = (8.2, 1.0, 0.5)  # mm: from the front, wide, deep (measured on the module)
LASER_RIB = (0.7, 0.4)  # mm: the cradle's rib in that groove, thick, deep (the groove is tapered and prints come out thicker)
LASER_CIRCUIT = (7.0, 7.2)  # mm: the control circuit's length behind the module, room for it (diameter)
LASER_COVER_TOP = 4.6  # mm, the cover's top above the beam axis (its gap to the cradle: TileParams.cover_gap)
LASER_SCREW = (2.2, 1.9, 9.0)  # mm: M2 clearance hole in the cover, pilot hole in the cradle (self-tapping), its depth
LASER_COUNTERBORE = (4.0, 2.0)  # mm: the counterbores for the screws' heads in the cover's top, diameter, depth
LASER_WIRES = (10.0, 11.0, 2.0)  # mm: the wire tunnel under the laser, wide, high (from the cavity's floor), its top edges' 45 degree chamfers
LASER_FUNNEL = (7.0, 6.0)  # mm: the funnels to the cell's contact holes, mouth (diagonal), length
COIN_CELL = (20.0, 3.2)  # mm, CR2032: diameter, thickness
MX_CUTOUT = 13.84  # mm, the Cherry MX plate cutout (square; 14 is the standard, a bit tighter holds the clips better)
MX_PLATE = 1.5  # mm, plate thickness the switch's clips latch under (the printed thickness)
MX_PLATE_MODEL = 1.0  # mm, the side ledges as modelled: bridges sag, so they print thicker
MX_BELOW = 15.6  # mm, room under the plate for the switch's housing and clips
LASER_HOUSING = 19.5  # mm, half the housing's length along X (the laser's front face)
KEYCAP = (18.0, 7.0, 1.2, 1.5)  # mm: the keycap's width at the bottom, height, wall, top thickness
KEYCAP_STEM = (7.6, 5.8, 4.0, 4.15, 1.35)  # mm: the switch's opening the stem fits in (X x Y; the stem is TileParams.keycap_clearance smaller), socket depth, the cross's arm length and width
LASER_FRONT = (2.3, 9.0)  # mm: where the front block (the cradle) starts along X, its half-width
LASER_FLOOR = 1.2  # mm, the housing's floor (the switch's cavity, the cell's slot) above the tile's top
CELL_PLUG = 4.0  # mm, the cell plug's bottom (its ends) above the cell's centre (its ribs: TileParams.cell_rib, cell_rib_width)
PLUG_PRY = (1.2, 3.0, 1.5, 1.0)  # mm, the notches at the plug's ends for a flat screwdriver: gap to the slot's end, depth from
# the top, the undercut's length into the plug, its height (at the notch's bottom)


def _box(x0, x1, y0, y1, z0, z1) -> Part:
    return Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * Box(x1 - x0, y1 - y0, z1 - z0)


def _laser_screws() -> list[tuple[float, float]]:
    """The cover's four M2 screws, two on either side of the module, near both of its ends (so the
    cover presses it down evenly along its length and it lies level)."""
    xs = (LASER_HOUSING - LASER_LENGTH + 1.7, LASER_HOUSING - 2.0)
    return [(x, y) for x in xs for y in (-6.3, 6.3)]


def _laser_bore(r: float) -> Part:
    """The module (radius r) and the room for its circuit behind it, on the beam axis."""
    xf = LASER_HOUSING
    x_back = xf - LASER_LENGTH
    bore = Pos(xf - (LASER_LENGTH + 0.1) / 2 + 0.05, 0, BEAM_HEIGHT) * Cylinder(r, LASER_LENGTH + 0.1, rotation=(0, 90, 0))
    x_split = LASER_FRONT[0]
    circuit = Pos((x_back + x_split - 0.2) / 2, 0, BEAM_HEIGHT) * Cylinder(LASER_CIRCUIT[1] / 2, x_back - x_split + 0.2 + 0.01,
                                                                          rotation=(0, 90, 0))
    return bore + circuit


def _laser_housing(c: Ctx) -> Part:
    """The housing in tile coordinates (z = 0 on the tile's top), beam along +X at BEAM_HEIGHT.

    Front block: a half-round cradle up to the beam axis that the laser module lies in, with
    a rib that fits the module's groove, and room for the control circuit behind it; a cover
    (_laser_cover) screwed on with four M2 screws clamps the module. Under the cradle a tunnel
    runs from the front face into the switch's cavity, to feed the wires straight to the cell's
    contacts. Rear block: the switch's cavity under a plate with the Cherry MX cutout on top,
    open towards the front above the cradle (the module's circuit and wires go in there), and
    behind it a slot the CR2032 cell drops into, its minus side facing the cavity: a wire
    through the wall at the cell's centre touches the minus side, a wire through a tunnel at
    the floor runs under the cell and touches its edge (plus). A window in the back lets you
    push the cell up and out."""
    sink = min(0.6, c.p.thickness - 1.0)
    xf = LASER_HOUSING
    zb = BEAM_HEIGHT
    r = LASER_DIAMETER / 2
    floor = LASER_FLOOR
    x_split, half_front = LASER_FRONT
    cav_x0 = x_split - MX_BELOW
    top_rear = zb + LASER_CIRCUIT[1] / 2 + 5.0 + MX_PLATE  # the switch's housing (5 mm under the plate) clears the circuit
    plate_bottom = top_rear - MX_PLATE_MODEL
    slot_w = COIN_CELL[1] + 0.3
    wall = 1.5
    slot_x1 = cav_x0 - wall
    slot_x0 = slot_x1 - slot_w
    half_y = COIN_CELL[0] / 2 + 0.4 + 1.2
    front = _box(x_split, xf, -half_front, half_front, -sink, zb)
    rear = _box(-xf, x_split, -half_y, half_y, -sink, top_rear)
    body = front + rear
    # The rear block's two upright front corners, beside the cradle, chamfered (looks only) at 45
    # degrees from the cradle's side face, also where the housing is sunk into the tile (so the
    # tile's top shows its own colour there).
    ch = half_y - half_front
    corner = Pos(0, 0, -sink - 1) * extrude(Polygon((x_split + 0.01, half_front), (x_split + 0.01, half_y + 0.01), (x_split - ch - 0.01, half_y + 0.01),
                                                    align=None), amount=top_rear + sink + 2)
    body = body - [corner, mirror(corner, Plane.XZ)]
    # The laser module's cradle with the rib for its groove, and room for its circuit.
    groove_from, groove_w, _ = LASER_GROOVE
    rib_w, rib_d = LASER_RIB
    rib_x = xf - groove_from - groove_w / 2
    rib = Pos(rib_x, 0, zb) * (Cylinder(r + 0.3, rib_w, rotation=(0, 90, 0))
                                - Cylinder(r - rib_d, rib_w, rotation=(0, 90, 0)))
    rib = rib & _box(rib_x - 1, rib_x + 1, -5, 5, zb - 5, zb)  # the lower half: the module drops onto it
    body = body - (_laser_bore(r) - rib)
    # The cover's screws: pilot holes for M2 self-tapping screws.
    d_screw, d_pilot, depth = LASER_SCREW
    body = body - [Pos(x, y, zb - depth / 2 + 0.05) * Cylinder(d_pilot / 2, depth + 0.1) for x, y in _laser_screws()]
    # The wire tunnel under the cradle, from the front face into the cavity. Its ceiling is a
    # bridge; its top edges are chamfered (45 degrees), so the bridge is narrower and its edges
    # rest on solid slopes, clear of the screws' pilot holes beside the tunnel.
    wires_w, wires_h, ch = LASER_WIRES
    a, z0, z1 = wires_w / 2, floor, floor + wires_h
    tunnel = Polygon((-a, z0), (a, z0), (a, z1 - ch), (a - ch, z1), (-a + ch, z1), (-a, z1 - ch), align=None)
    body = body - Pos(x_split - 0.1, 0, 0) * extrude(Plane.YZ * tunnel, amount=xf - x_split + 0.2)
    # The switch's cavity (open to the front above the cradle) and the plate's cutout. The
    # plate's ledge round the cutout is printed over the cavity in two steps: one layer of two
    # bridges along Y (front and back, wall to wall), then the side ledges bridging along X from
    # one of those to the other. Modelled MX_PLATE_MODEL thick at the sides and one layer more at
    # the front and back, as the bridges sag and print thicker (about MX_PLATE).
    bridge = 0.2  # one layer
    body = body - _box(cav_x0, x_split + 0.1, -MX_BELOW / 2, MX_BELOW / 2, floor, plate_bottom - bridge)
    cx = cav_x0 + MX_BELOW / 2
    body = body - _box(cx - MX_CUTOUT / 2, cx + MX_CUTOUT / 2, -MX_BELOW / 2, MX_BELOW / 2, plate_bottom - bridge - 0.01, plate_bottom)
    body = body - _box(cx - MX_CUTOUT / 2, cx + MX_CUTOUT / 2, -MX_CUTOUT / 2, MX_CUTOUT / 2, plate_bottom - 0.1, top_rear + 0.1)
    # A block on the cavity's floor in front of the cell's wall, wall to wall, with a funnel to each contact hole
    # (diamond-shaped, 45 degree faces, so they print without support), in line with the wire
    # tunnel under the laser: a wire pushed in from the front finds its hole.
    mouth, funnel_len = LASER_FUNNEL
    zc = floor + COIN_CELL[0] / 2
    body = body + _box(cav_x0 - 0.01, cav_x0 + funnel_len, -MX_BELOW / 2 - 0.01, MX_BELOW / 2 + 0.01, floor - 0.01, zc + mouth / 2 + 1.0)

    def funnel(z: float, small: float) -> Part:
        ends = [Pos(x, 0, z) * (Plane.YZ * Rot(0, 0, 45) * Rectangle(d / math.sqrt(2), d / math.sqrt(2)))
                for x, d in ((cav_x0 - 0.01, small), (cav_x0 + funnel_len + 0.01, mouth))]
        return Part(loft(ends).wrapped)

    funnels = [funnel(zc, 1.8),
               funnel(floor + 0.7, 2.2) & _box(cav_x0 - 1, cav_x0 + funnel_len + 1, -mouth, mouth, floor, floor + mouth)]
    # The coin cell's slot (open at the top), its contacts and the window to push it out.
    cell_r = COIN_CELL[0] / 2
    body = body - _box(slot_x0, slot_x1, -cell_r - 0.4, cell_r + 0.4, floor, top_rear + 0.1)
    zc = floor + cell_r
    minus_hole = Pos((slot_x1 + cav_x0) / 2, 0, zc) * Cylinder(0.7, wall + 0.2, rotation=(0, 90, 0))
    minus_groove = _box(slot_x1 - 0.01, slot_x1 + 0.3, -0.5, 0.5, zc - 4.0, zc)
    plus_tunnel = _box(slot_x1 - 0.1, cav_x0 + 0.1, -0.7, 0.7, floor - 0.01, floor + 1.4)
    plus_groove = _box(slot_x0, slot_x1, -0.5, 0.5, floor - 0.3, floor + 0.01)
    window = _box(-xf - 0.1, slot_x0 + 0.01, -6.0, 6.0, floor + 4.0, floor + COIN_CELL[0] - 2.0)
    return Part((body - [minus_hole, minus_groove, plus_tunnel, plus_groove, window] - funnels).wrapped)


def _laser_cover(gap: float) -> Part:
    """The cover over the cradle, in place (tile coordinates, z = 0 on the tile's top): the
    upper half of the module's bore, `gap` above the cradle so the screws clamp the module,
    with the four M2 clearance holes, counterbored from the top (LASER_COUNTERBORE). The cover
    prints top down, so each counterbore's floor is printed over it as on the switch's plate:
    one layer of two bridges (along Y, a hole's width apart), then one of two along X on them,
    leaving a square the size of the hole."""
    zb = BEAM_HEIGHT
    top = LASER_COVER_TOP
    x_split, half_front = LASER_FRONT
    cover = _box(x_split, LASER_HOUSING, -half_front, half_front, zb + gap, zb + top)
    cover = cover - _laser_bore(LASER_DIAMETER / 2)
    d_hole = LASER_SCREW[0]
    d_bore, depth = LASER_COUNTERBORE
    bridge = 0.2  # one layer
    z_floor = zb + top - depth
    for x, y in _laser_screws():
        bore = Pos(x, y, z_floor) * Cylinder(d_bore / 2, depth + 1, align=(Align.CENTER, Align.CENTER, Align.MIN))
        slot = (_box(x - d_hole / 2, x + d_hole / 2, y - d_bore / 2, y + d_bore / 2, z_floor - bridge, z_floor + 0.01)
                & Pos(x, y, z_floor - 1) * Cylinder(d_bore / 2, 2, align=(Align.CENTER, Align.CENTER, Align.MIN)))
        square = _box(x - d_hole / 2, x + d_hole / 2, y - d_hole / 2, y + d_hole / 2, z_floor - 2 * bridge, z_floor - bridge + 0.01)
        hole = Pos(x, y, zb + top / 2) * Cylinder(d_hole / 2, top + 1)
        cover = cover - [bore, slot, square, hole]
    return Part(cover.wrapped)


BEAM_LINE = (1.2, 0.6, 2.0)  # mm, the red line on the cover's top along the beam: width, depth; length at the front that goes down to the module


def _beam_line(gap: float) -> Part:
    """A red line inlaid in the cover's top (in place, tile coordinates), along the beam (X)
    over the module's axis, from the cover's back edge to its front edge; at the front (where
    the beam leaves) it goes down through the cover to the module."""
    width, depth, front = BEAM_LINE
    top = BEAM_HEIGHT + LASER_COVER_TOP
    line = (_box(LASER_FRONT[0], LASER_HOUSING, -width / 2, width / 2, top - depth, top)
            + _box(LASER_HOUSING - front, LASER_HOUSING, -width / 2, width / 2, BEAM_HEIGHT, top))
    return Part((line & _laser_cover(gap)).wrapped)


def _keycap(clearance: float) -> Part:
    """A plain Cherry MX keycap (1u), upside down as printed: flat top on the bed (z = 0), the
    skirt and the stem with its cross socket pointing up, so it needs no supports. The sides
    slope in towards the top; the stem (rectangular, longer along X: more wall at those arm tips)
    ends level with the skirt."""
    width, height, wall, top = KEYCAP
    open_x, open_y, depth, arm, arm_w = KEYCAP_STEM
    stem_x, stem_y = open_x - clearance, open_y - clearance
    taper = 14.0  # degrees, sides from upright
    inset = math.tan(math.radians(taper))
    # Built top up (the bed is the cap's top), so it widens upwards: extrude from the narrow top.
    narrow = width - 2 * height * inset
    outer = extrude(Rectangle(narrow, narrow), amount=height, taper=-taper)
    try:
        outer = chamfer(outer.edges().group_by(Axis.Z)[0], 0.4)  # the cap's top edge (on the bed)
        outer = fillet(outer.edges().filter_by(lambda e: abs(e.tangent_at(0.5).Z) > 0.5), 1.0)
    except Exception:
        pass
    h_in = height - top
    inner_narrow = width - 2 * wall - 2 * h_in * inset
    inner = Pos(0, 0, top) * extrude(Rectangle(inner_narrow, inner_narrow), amount=h_in + 0.01, taper=-taper)
    stem = Pos(0, 0, top - 0.01) * extrude(RectangleRounded(stem_x, stem_y, 0.5), amount=h_in + 0.01)
    fillet_c = 0.5  # a 45 degree chamfer where the stem meets the cap's top (strength)
    stem = stem + Pos(0, 0, top - 0.01) * extrude(RectangleRounded(stem_x + 2 * fillet_c, stem_y + 2 * fillet_c, 0.5 + fillet_c),
                                                  amount=fillet_c + 0.01, taper=45)
    cross = (Pos(0, 0, height - depth) * Box(arm, arm_w, depth + 0.1, align=(Align.CENTER, Align.CENTER, Align.MIN))
             + Pos(0, 0, height - depth) * Box(arm_w, arm, depth + 0.1, align=(Align.CENTER, Align.CENTER, Align.MIN)))
    return Part((outer - inner + stem - cross).wrapped)


def _cell_plug(interference: float, rib_width: float) -> Part:
    """The plug that keeps the coin cell in its slot (the housing upside down, a bump): pushed
    into the slot on top of the cell, flush with the housing's top, its round bottom on the
    cell (pressing it onto its contact wires); two crush ribs at its ends (`interference`,
    `rib_width` wide) hold it by friction. To pull it out: a notch at each end leaves a gap to
    the slot's end for a small flat screwdriver, with an undercut at its bottom that the
    blade's tip hooks under, levering on the slot's end (two screwdrivers lift it evenly); or
    push the cell up through the back window. As printed: lying flat (z = 0 on the bed), its length along X,
    the cell's side towards -Y; the notch is cut through it, so it needs no support."""
    above = CELL_PLUG
    cell_r = COIN_CELL[0] / 2
    zc = LASER_FLOOR + cell_r
    top_rear = BEAM_HEIGHT + LASER_CIRCUIT[1] / 2 + 5.0 + MX_PLATE  # as in _laser_housing
    height = top_rear - (zc + above)
    half = cell_r + 0.4 - 0.15  # the slot's half-length, less clearance
    thick = COIN_CELL[1] + 0.3 - 0.2
    face = Rectangle(2 * half, height, align=(Align.CENTER, Align.MIN)) - Pos(0, -above) * Circle(cell_r)
    plug = extrude(face, amount=thick)
    rib_len = height - 1.0  # from the top down, leaving a lead-in at the bottom
    if interference > -0.15:
        for sx in (-1, 1):
            x = sx * (half + (0.15 + interference) / 2)
            plug = plug + Pos(x, height - rib_len / 2, thick / 2) * Box(0.15 + interference + 0.02, rib_len, rib_width)
    gap, depth, under, under_h = PLUG_PRY
    notch = Pos(half - gap, height - depth) * Rectangle(gap + 1.0, depth + 1.0, align=(Align.MIN, Align.MIN))
    undercut = Pos(half - gap - under, height - depth) * Rectangle(under + 0.01, under_h, align=(Align.MIN, Align.MIN))
    cut = Pos(0, 0, -0.5) * extrude(notch + undercut, amount=thick + 1.0)
    plug = plug - cut - mirror(cut, Plane.YZ)  # at both ends: two screwdrivers lift it evenly
    return Part(plug.wrapped)


def _laser_holder(c: Ctx) -> Design:
    """A housing for a real laser module (LASER_DIAMETER x LASER_LENGTH, with a control circuit
    and wires behind it), a CR2032 cell and a Cherry MX switch on top: pressing the switch
    lights the laser. The beam leaves the housing's front face along +X on the tile's centre
    line, BEAM_HEIGHT above the top (the height of a mirror holder's disc centre). The cover
    that clamps the module and a
    keycap for the switch are printed beside the tile (+Y), upside down (flat top on the bed);
    the plug that keeps the cell in (_cell_plug) on the other side (-Y), lying flat."""
    zb = BEAM_HEIGHT
    top = LASER_COVER_TOP
    y_edge = float(outline_points(c.p)[:, 1].max())
    flip = Pos(0, y_edge + GRID_SPACING + LASER_FRONT[1], zb + top) * Rot(180, 0, 0)  # the cover printed top down
    arrow = _beam_line(c.p.cover_gap)
    loose = flip * (_laser_cover(c.p.cover_gap) - arrow)
    y_row = y_edge + GRID_SPACING + LASER_FRONT[1]
    cap = Pos(LASER_FRONT[0] - GRID_SPACING - KEYCAP[0] / 2, y_row, 0) * _keycap(c.p.keycap_clearance)
    y_low = float(outline_points(c.p)[:, 1].min())
    cell_plug = _cell_plug(c.p.cell_rib, c.p.cell_rib_width)
    plug = Pos(0, y_low - GRID_SPACING - cell_plug.bounding_box().max.Y, 0) * cell_plug
    if c.assembled:
        return Design("dark_grey", [Layer("steel", None, solids=[Pos(0, c.cy, 0) * _laser_housing(c)])],
                      loose=[(colour, Part((Pos(0, c.cy, c.p.thickness) * s).wrapped), name) for colour, s, name in _laser_assembly(c)],
                      edge=_axis_dots(c))
    return Design("dark_grey", [Layer("steel", None, solids=[Pos(0, c.cy, 0) * _laser_housing(c)])],
                  loose=[("steel", Part(loose.wrapped), "cover"), ("red", Part((flip * arrow).wrapped), "line"),
                         ("red", Part(cap.wrapped), "keycap"), ("steel", Part(plug.wrapped), "plug")],
                  edge=_axis_dots(c))


def _laser_assembly(c: Ctx) -> list[tuple[str, Part]]:
    """For the assembled view, in tile coordinates (z = 0 on the tile's top): the cover on the
    module, the plug in the cell's slot, the keycap on the switch, and simple
    models of the bought parts (the laser module, the CR2032 cell, the Cherry MX switch)."""
    zb = BEAM_HEIGHT
    xf = LASER_HOUSING
    x_split = LASER_FRONT[0]
    cav_x0 = x_split - MX_BELOW
    slot_x1 = cav_x0 - 1.5
    slot_x0 = slot_x1 - (COIN_CELL[1] + 0.3)
    cell_r = COIN_CELL[0] / 2
    zc = LASER_FLOOR + cell_r
    top_rear = zb + LASER_CIRCUIT[1] / 2 + 5.0 + MX_PLATE
    cx = cav_x0 + MX_BELOW / 2
    arrow = _beam_line(c.p.cover_gap)
    cover = _laser_cover(c.p.cover_gap) - arrow  # on the module: the screws clamp it, the gap stays
    # The plug as printed has its length along X and its height along Y: turn it upright into the slot.
    plug = _cell_plug(c.p.cell_rib, c.p.cell_rib_width)
    plug = plug.moved(Location(Plane(origin=(slot_x0 + 0.1, 0, zc + CELL_PLUG), x_dir=(0, 1, 0), z_dir=(1, 0, 0))))
    cell = Pos(slot_x0 + 0.05 + COIN_CELL[1] / 2, 0, zc) * Cylinder(cell_r, COIN_CELL[1], rotation=(0, 90, 0))
    module = Pos(xf - LASER_LENGTH / 2, 0, zb) * Cylinder(LASER_DIAMETER / 2 - 0.05, LASER_LENGTH, rotation=(0, 90, 0))
    lens = Pos(xf - 0.25, 0, zb) * Cylinder(1.5, 0.6, rotation=(0, 90, 0))
    switch = (_box(cx - 6.9, cx + 6.9, -6.9, 6.9, top_rear - 5.0, top_rear)
              + _box(cx - 7.3, cx + 7.3, -7.3, 7.3, top_rear, top_rear + 5.0))
    cap = Pos(cx, 0, top_rear + 5.0 + KEYCAP[1]) * Rot(180, 0, 0) * _keycap(c.p.keycap_clearance)
    return [("steel", Part(cover.wrapped), "cover"), ("red", arrow, "line"), ("steel", plug, "plug"), ("light_grey", cell, "cell"),
            ("gold", Part((module - lens).wrapped), "laser"), ("red", Part(lens.wrapped), "lens"), ("black", switch, "switch"),
            ("red", cap, "keycap")]


def _laser_housing_corners(c: Ctx) -> np.ndarray:
    half_y = COIN_CELL[0] / 2 + 0.4 + 1.2
    return np.array([[-LASER_HOUSING, -half_y], [LASER_HOUSING, -half_y], [LASER_HOUSING, half_y],
                     [-LASER_HOUSING, half_y]]) + (0.0, c.cy)


def _bridge(c: Ctx) -> Design:
    """A humpback stone bridge carrying a dirt road across a river, with a parapet on either
    side, between grassy banks. The road runs along X from edge to edge (ramps down to the tile
    edges, so it goes on to the next tile), the river along Y. The arch is pointed, two circular
    arcs that slope 55 degrees at the sides and 22 at the top: no underside is flatter than 20
    degrees, so it prints without supports."""
    k, by = c.k, c.cy
    rw = 12 * k  # river width
    ow = rw + 2 * k  # arch opening: the abutments stand on the banks
    bw = 12 * k  # bridge width (along Y)
    pt = max(1.2, 1.2 * k)  # parapet thickness
    ph = max(1.5, 1.5 * k)  # parapet height above the road
    sink = min(0.6, c.p.thickness - 1.0)
    hs = 1.0 * k  # the arch's sides rise straight this high above the water, then curve to a point
    side_deg, top_deg = 55.0, 22.0  # slope of each arc at the side and at the top
    th_s, th_a = math.radians(90 + side_deg), math.radians(90 + top_deg)  # (angles seen from the arc's centre)
    radius = ow / 2 / (math.cos(th_a) - math.cos(th_s))
    rise = radius * (math.sin(th_a) - math.sin(th_s))
    top = hs + rise + max(1.6, 1.6 * k)  # road surface over the arch
    a = ow / 2 + 1.5 * k  # level over the arch, ramps beyond
    edge = 0.4  # road height at the tile edges
    xw = c.w / 2 + 1  # (cut off at the tile's outline)

    def road(x: float) -> float:
        return top if abs(x) <= a else edge + (top - edge) * (xw - abs(x)) / (xw - a)

    xs = [-xw, -a, a, xw]
    outer = [(-xw, -sink), (xw, -sink)] + [(x, road(x)) for x in reversed(xs)]
    # The right-hand arc, from its side up to the top, mirrored from the left-hand one.
    left = [(-ow / 2 + radius * (math.cos(th) - math.cos(th_s)), hs + radius * (math.sin(th) - math.sin(th_s)))
            for th in np.linspace(th_s, th_a, 12)]
    right = [(-x, z) for x, z in left]
    opening = [(-ow / 2, -sink - 1), (ow / 2, -sink - 1)] + right + [(-x, z) for x, z in reversed(right[:-1])]
    body = _fin(outer, bw, 0, 0, by) - _fin(opening, bw + 2, 0, 0, by)
    rail = [(x, road(x) - 0.5) for x in xs] + [(x, road(x) + ph) for x in reversed(xs)]
    for sy in (-1, 1):
        body = body + _fin(rail, pt, 0, 0, by + sy * (bw / 2 - pt / 2))
    surface = [(x, road(x) - 0.8) for x in xs] + [(x, road(x)) for x in reversed(xs)]
    dirt = _clip_to_tile(c, _fin(surface, bw - 2 * pt, 0, 0, by), top + ph)
    stone = _clip_to_tile(c, Part((body - dirt).wrapped), top + ph)

    river = _rect(-rw / 2, -c.h, rw / 2, c.h)
    ripples = []
    for x, y in c.grid(rw, 5.5 * k, stagger=True, jitter=0.8 * k):
        if abs(x) < 0.15 * rw and abs(y - by) > bw / 2 + 2 * k and c.inside(x, y, 2 * k):
            ripples.append(_wave(x, y, 0.55 * rw, 0.7 * k, c.line(1.2)))
    clear = lambda x, y, r: abs(x) > rw / 2 + r + 0.8 and abs(y - by) > bw / 2 + r + 0.8  # off the river and bridge
    tufts = [_blob(x, y, r, c.rng, 8, 0.3) for x, y, r in c.scatter(int(c.area / 90), 0.8 * k, 1.4 * k, 1.0) if clear(x, y, r)]
    stones = [_blob(x, y, r, c.rng, 7, 0.25) for x, y, r in c.scatter(int(c.area / 60), 0.5 * k, 1.0 * k, 0.6)
              if clear(x, y, r) and abs(x) < rw / 2 + 3.5 * k]  # pebbles along the water's edge
    water = -c.hgt(0.4)
    return Design("green", [Layer("blue", river, height=water),
                            Layer("light_blue", _union(ripples), height=water + 0.3),
                            Layer("dark_green", _union(tufts), c.hgt(0.6), taper=25),
                            Layer("grey", _union(stones), c.hgt(0.6), taper=30, name="pebbles"),
                            Layer("grey", None, solids=[stone], name="bridge"),
                            Layer("brown", None, solids=[dirt])])


def _bridge_arch(c: Ctx) -> Design:
    """A tied-arch (bowstring) bridge: a flat road deck across a river that fills 80% of the tile
    width, with a red steel arch on either side of the deck, its ends tied by the deck, vertical
    hangers from the arches to the deck and cross-braces between the arches at the top. The road
    runs along X and ramps down to the tile edges on the shores (10% of the width each), so it
    goes on to the next tile; a white dashed line along its middle. In print the deck spans the
    river with nothing under it (a bridge of 80% of the tile width; a slicer handles that), every
    other underside is a short span between hangers or ribs."""
    k, by = c.k, c.cy
    s = 0.4 * c.w  # half the river: the shores are 10% of the width each
    xw = c.w / 2 + 1  # (cut off at the tile's outline)
    bw = 10 * k  # deck width (along Y)
    rib_t = max(1.2, 1.4 * k)  # arch rib and hanger thickness (along Y)
    rib_d = max(1.6, 2.0 * k)  # arch rib depth (vertical)
    sink = min(0.6, c.p.thickness - 1.0)
    deck_top, deck_t, edge = 3.5 * k, max(1.4, 1.6 * k), 0.4
    rise = 0.6 * s  # of the arch above the deck

    def upper(x: float) -> float:  # top of the arch rib (its ends go 0.6 mm into the deck)
        return deck_top - 0.6 + (rise + 0.6) * (1 - (x / s) ** 2)

    def lower(x: float) -> float:
        return max(deck_top - 0.6, upper(x) - rib_d)

    deck_profile = [(-xw, -sink), (-s, -sink), (-s, deck_top - deck_t), (s, deck_top - deck_t), (s, -sink), (xw, -sink),
                    (xw, edge), (s, deck_top), (-s, deck_top), (-xw, edge)]
    deck = _fin(deck_profile, bw, 0, 0, by)
    xs = np.linspace(-s, s, 41)
    # The arch with its hangers as one outline (x, z), made solid once per side: much faster than
    # joining every hanger to it.
    outline = [_poly([(x, upper(x)) for x in xs] + [(x, lower(x)) for x in xs[-2:0:-1]])]
    hanger_w = max(MIN_LINE, 1.0 * k)
    step = 4 * k
    for x in np.arange(-s + step, s - step / 2, step):
        if abs(x) < s - 2 * k and lower(x) - deck_top > 1:
            outline.append(_rect(x - hanger_w / 2, deck_top - 0.3, x + hanger_w / 2, lower(x) + 0.3))
    arch = extrude(Plane.XZ * _union(outline), amount=rib_t / 2, both=True)
    steel = Pos(0, by - (bw / 2 - rib_t / 2), 0) * arch + Pos(0, by + (bw / 2 - rib_t / 2), 0) * arch
    # Cross-braces between the arches, curved like them, so their tops are flush with the arches'.
    brace = max(1.2, 1.2 * k)
    for x0 in (-0.3 * s, 0.0, 0.3 * s):
        bx = np.linspace(x0 - brace / 2, x0 + brace / 2, 6)
        shape = _poly([(x, upper(x)) for x in bx] + [(x, upper(x) - brace) for x in bx[::-1]])
        steel = steel + Pos(0, by, 0) * extrude(Plane.XZ * shape, amount=(bw - rib_t) / 2, both=True)
    dashes = Pos(0, 0, deck_top - 0.4) * extrude(_union([_rect(x, by - MIN_LINE / 2, x + 3 * k, by + MIN_LINE / 2)
                                                          for x in np.arange(-s + 2.5 * k, s - 2 * k, 5 * k)]), amount=0.4)
    deck = deck - dashes
    steel = steel - deck
    top = deck_top + rise + 1
    deck, steel, dashes = (_clip_to_tile(c, Part(part.wrapped), top) for part in (deck, steel, dashes))

    river = _rect(-s, -c.h, s, c.h)
    ripples = []
    for x, y in c.grid(8 * k, 5.5 * k, stagger=True, jitter=0.8 * k):
        if abs(x) < s - 3.5 * k and abs(y - by) > bw / 2 + 2 * k and c.inside(x, y, 2 * k):
            ripples.append(_wave(x, y, 5 * k, 0.6 * k, c.line(1.2)))
    tufts = [_blob(x, y, r, c.rng, 8, 0.3) for x, y, r in c.scatter(int(c.area / 60), 0.6 * k, 1.0 * k, 0.8)
             if abs(x) > s + r + 0.5 and abs(y - by) > bw / 2 + r + 0.8]
    water = -c.hgt(0.4)
    return Design("green", [Layer("blue", river, height=water),
                            Layer("light_blue", _union(ripples), height=water + 0.3),
                            Layer("dark_green", _union(tufts), c.hgt(0.6), taper=25),
                            Layer("dark_grey", None, solids=[deck]),
                            Layer("white", None, solids=[dashes], name="road lines"),
                            Layer("red", None, solids=[steel])])


# --- Connector: a sleeve that joins two tiles of the same shape ---

# Wall thickness and clearance are parameters (TileParams.wall, .clearance): 1.2 and 0.1 mm by
# default; 0.8 mm walls printed poorly and no clearance was too tight.
CONNECTOR_SOCKET = 2.4  # mm, how deep a tile goes in from either side (all heights multiples of 0.2 mm layers)
CONNECTOR_STOP_HEIGHT = 0.6  # mm, height of the stops halfway up: three layers of 0.2 mm
CONNECTOR_HEIGHT = 2 * CONNECTOR_SOCKET + CONNECTOR_STOP_HEIGHT  # mm, total height
CONNECTOR_CORNER = 5.0  # mm, how far a corner stop reaches along each wall from the corner
CONNECTOR_CIRCLE_STOPS = 4  # a round connector gets this many flat stops, cut off by a straight bridge
CONNECTOR_CIRCLE_DEPTH = 1.0  # mm, how far such a stop reaches in, at its middle
CONNECTOR_BULGE = 0.5  # mm, how far a clamping bulge sticks out of the wall
CONNECTOR_BULGE_LENGTH = 10.0  # mm, its length along the wall at most (a third of a shorter edge)
CONNECTOR_TYPES = ("connector_corners",)
CONNECTOR_COLOUR = "grey"


def _connector(c: Ctx) -> Design:
    return Design(CONNECTOR_COLOUR, [])  # the sleeve itself is made by _connector_body


def _grow_polygon(pts: np.ndarray, d: float) -> np.ndarray:
    """A convex counterclockwise polygon with every edge moved outwards by d (sharp corners)."""
    if not d:
        return pts
    out = []
    n = len(pts)
    for i in range(n):
        a, v, b = pts[i - 1], pts[i], pts[(i + 1) % n]
        n1 = np.array([(v - a)[1], -(v - a)[0]]) / np.hypot(*(v - a))  # outward normals of the two edges
        n2 = np.array([(b - v)[1], -(b - v)[0]]) / np.hypot(*(b - v))
        out.append(v + d * (n1 + n2) / (1 + float(n1 @ n2)))  # where the two moved edges meet
    return np.array(out)


def _corner_stops(p: TileParams) -> list[Sketch]:
    """Flat stops across the inside corners: a triangle reaching CONNECTOR_CORNER along both
    walls from every corner; its third edge is a bridge from wall to wall. A circle has no
    corners: it gets CONNECTOR_CIRCLE_STOPS segments, each cut off by a straight bridge
    CONNECTOR_CIRCLE_DEPTH from the wall at its middle. All measured from the inside of the
    wall, i.e. the tile outline grown by the clearance."""
    pts = _grow_polygon(outline_points(p), p.clearance)
    if p.shape == "circle":
        r = p.size / 2 + p.clearance
        half = math.acos((r - CONNECTOR_CIRCLE_DEPTH) / r)  # half the angle the bridge spans
        stops = []
        for k in range(CONNECTOR_CIRCLE_STOPS):
            mid = math.radians(45 + k * 360 / CONNECTOR_CIRCLE_STOPS)
            a = np.linspace(mid - half, mid + half, 12)
            stops.append(_poly(np.column_stack([r * np.cos(a), r * np.sin(a)])))  # the arc, closed by the chord
        return stops
    stops = []
    n = len(pts)
    for i in range(n):
        v, before, after = pts[i], pts[i - 1], pts[(i + 1) % n]
        reach = min(CONNECTOR_CORNER, 0.4 * float(np.hypot(*(after - v))), 0.4 * float(np.hypot(*(before - v))))
        a = v + reach * (before - v) / np.hypot(*(before - v))
        b = v + reach * (after - v) / np.hypot(*(after - v))
        stops.append(_poly([a, v, b]))
    return stops


def _bulge(length: float, z0: float, z1: float) -> Part:
    """A clamping bulge on the inside of a wall, in its own frame: x along the wall (centred),
    y inwards from the wall's inner face, z up from z0 to z1. CONNECTOR_BULGE high, with 45
    degree slopes all round, so a tile slides over it and it prints without support; it
    reaches 0.4 mm into the wall to join it."""
    d, sink = CONNECTOR_BULGE, 0.4
    side = Plane.YZ * Polygon(*[(-sink, z0), (0, z0), (d, z0 + d), (d, z1 - d), (0, z1), (-sink, z1)],
                               align=None)  # across the wall: (y, z)
    plan = _poly([(-length / 2, -sink), (-length / 2, 0), (-length / 2 + d, d), (length / 2 - d, d),
                  (length / 2, 0), (length / 2, -sink)])  # seen from above: (x, y), counterclockwise
    across = extrude(side, amount=length / 2 + 1, both=True)
    along = Pos(0, 0, z0 - 1) * extrude(plan, amount=z1 - z0 + 2)
    return Part((across & along).wrapped)


def _connector_bulges(p: TileParams) -> list[Part]:
    """Clamping bulges on the inside of the walls, at the middle of the edges: two opposite
    edges get one in the lower socket, two others one in the upper socket, so each tile is
    clamped from two directions and the sleeve flexes. A hexagon has three pairs of opposite
    edges: the third pair gets none. A triangle has no opposite edges: every edge gets one in
    both sockets. A circle gets four, a quarter turn apart."""
    lower = (0.2, CONNECTOR_SOCKET)
    upper = (CONNECTOR_SOCKET + CONNECTOR_STOP_HEIGHT, CONNECTOR_HEIGHT - 0.2)
    if p.shape == "circle":
        r = p.size / 2 + p.clearance
        length = min(CONNECTOR_BULGE_LENGTH, 0.3 * r)  # short, as the wall curves away from it
        places = [((r * math.cos(t), r * math.sin(t)), math.degrees(t) + 90, [lower if k % 2 == 0 else upper], length)
                  for k, t in enumerate(np.radians(np.arange(4) * 90.0))]
    else:
        pts = _grow_polygon(outline_points(p), p.clearance)
        n = len(pts)
        places = []
        for i in range(n):
            p0, p1 = pts[i], pts[(i + 1) % n]
            edge = float(np.hypot(*(p1 - p0)))
            if n == 3:
                halves = [lower, upper]
            elif n == 6:
                halves = [[lower], [upper], []][i % 3]
            else:
                halves = [lower if i % 2 == 0 else upper]
            places.append(((p0 + p1) / 2, math.degrees(math.atan2(*(p1 - p0)[::-1])),
                           halves, min(CONNECTOR_BULGE_LENGTH, edge / 3)))
    out = []
    for (x, y), angle, halves, length in places:
        for z0, z1 in halves:  # the edge runs along x, counterclockwise: inwards is +y
            out.append(Location((float(x), float(y), 0), (0, 0, angle)) * _bulge(length, z0, z1))
    return out


def _connector_body(c: Ctx) -> Part:
    """The sleeve, bottom at z = 0: the tile outline grown by the clearance inside, a wall
    around it, halfway up the corner stops (_corner_stops), and the clamping bulges
    (_connector_bulges). Corners stay sharp, like the tile's."""
    p = c.p
    inner = _sk(offset(c.outline, p.clearance, kind=Kind.INTERSECTION)) if p.clearance else c.outline
    outer = _sk(offset(inner, p.wall, kind=Kind.INTERSECTION))
    wall = extrude(_sk(outer - inner), amount=CONNECTOR_HEIGHT)
    stop = _sk(inner & _union(_corner_stops(c.p)))
    stops = Pos(0, 0, CONNECTOR_SOCKET) * extrude(stop, amount=CONNECTOR_STOP_HEIGHT)
    return _fuse([Part(wall.wrapped), Part(stops.wrapped)] + _connector_bulges(p))


@dataclass
class TileType:
    title: str
    group: str
    build: Callable[[Ctx], Design]
    description: str


TILE_TYPES = {
    "earth": TileType("Earth", "Terrain", _earth, "brown soil with raised clods and stones"),
    "sand": TileType("Sand", "Terrain", _sand, "sand with raised wind ripples and pebbles"),
    "grass": TileType("Grass", "Terrain", _grass, "tufts of upright grass blades with a few flowers"),
    "asphalt": TileType("Asphalt", "Terrain", _asphalt, "flat road with a dashed centre line and edge lines"),
    "cobblestone": TileType("Cobblestone", "Terrain", _cobblestone, "uneven cobbles with sunken, mossy joints"),
    "wood": TileType("Wooden floor", "Terrain", _wood, "planks with sunken seams and grain, raised nail heads"),
    "dune": TileType("Dune", "Terrain", _dune, "a sand dune across the tile: rippled windward slope, sharp crest, steep slip face"),
    "mountain": TileType("Mountain", "Terrain", _mountain, "rocky mountain with a snowy top and a second peak, on grassland"),
    "bricks": TileType("Bricks", "Terrain", _bricks, "brick wall in running bond with deep mortar joints"),
    "water": TileType("Water", "Elements", _water, "raised waves with white foam"),
    "sea": TileType("Sea", "Elements", _sea, "rolling sea: big waves across the tile with foam on the crests"),
    "thunderstorm": TileType("Thunderstorm", "Elements", _thunderstorm,
                             "a lightning bolt striking the wet ground, with a scorch mark, slanting rain and puddles"),
    "rain": TileType("Rain", "Elements", _rain, "raised drops and streaks"),
    "ice": TileType("Ice", "Elements", _ice, "ice with sunken cracks and shine"),
    "fire": TileType("Fire", "Elements", _fire, "standing flames (crossed plates) and embers"),
    "lava": TileType("Lava", "Elements", _lava, "raised dark rock floating on glowing lava"),
    "spikes": TileType("Spikes", "Objects", _spikes, "a trap of raised steel spikes"),
    "door": TileType("Door (flat)", "Objects", _door, "trapdoor: raised planks and braces in a frame, gold handle and keyhole"),
    "door_upright": TileType("Door (upright)", "Objects", _door_upright,
                             "plank door in an arched frame as wide as the tile; gold knob on both sides"),
    "button": TileType("Button", "Objects", _button, "raised red push button in a hazard ring"),
    "pit": TileType("Pit", "Objects", _pit, "sunken black hole with a raised, cracked rim"),
    "arrow": TileType("Arrow", "Objects", _arrow, "raised direction or conveyor arrow, pointing to +Y"),
    "portal": TileType("Portal (flat)", "Objects", _portal, "raised swirling teleporter"),
    "portal_upright": TileType("Portal (upright)", "Objects", _portal_upright,
                               "standing arch that a game piece can walk through, with a glowing lining and a swirl on the floor"),
    "star": TileType("Star (flat)", "Objects", _star_tile, "raised gold star, for a bonus or goal"),
    "star_upright": TileType("Star (upright)", "Objects", _star_upright, "gem-bevelled gold star standing on its two lower points"),
    "finish": TileType("Finish", "Objects", _finish, "chequered start or finish"),
    "ship": TileType("Ship", "Objects", _ship,
                     "sailing ship on the waves with a mainsail and a jib, sailing along the tile (+X), with its wake behind"),
    "bulb": TileType("Light bulb", "Objects", _bulb, "light bulb standing on its screw socket, shining yellow rays on the floor"),
    "key": TileType("Key", "Objects", _key, "old gold key lying on a dark red cushion"),
    "weight": TileType("100t weight", "Objects", _weight, "cartoon iron weight marked 100t, landed on cracked earth"),
    "bridge": TileType("Bridge", "Objects", _bridge,
                       "humpback stone bridge carrying a dirt road across a river, with parapets, between grassy banks"),
    "bridge_arch": TileType("Bridge (tied arch)", "Objects", _bridge_arch,
                            "steel tied-arch bridge carrying a road across a wide river: red arches on both sides of the deck, "
                            "hangers and cross-braces; narrow grassy shores"),
    "laser": TileType("Laser", "Objects", _laser, "a horizontal red laser beam from a steel emitter with a black lens, across the tile"),
    "mirror": TileType("Mirror (diagonal)", "Objects", _mirror,
                       "upright steel mirror standing along the diagonal"),
    "laser_holder": TileType("Laser holder (real laser)", "Objects", _laser_holder,
                             f"housing for a real \u00d8{LASER_DIAMETER:g} x {LASER_LENGTH:g} mm laser module (in a cradle with a rib in its "
                             f"groove, clamped by a cover with four M2 x 6-10 mm screws (socket heads sunk in 4 mm counterbores), two on either side; the cover, a red keycap and a plug that keeps the cell in are printed beside the tile), a tunnel under "
                             f"the laser to feed the wires to the cell, a CR2032 cell in a slot and a Cherry MX switch on top "
                             f"({MX_CUTOUT:g} mm cutout; its plate is modelled {MX_PLATE_MODEL:g} mm thick at the sides and {MX_PLATE_MODEL + 0.2:g} mm at the front and back, as the bridges sag and print thicker); the beam "
                             f"leaves along +X on the centre line, {BEAM_HEIGHT:g} mm above the tile's top, like a mirror holder's "
                             "disc centre; a red (+X) and a green (+Y) half disc in the side walls at the bottom edge, as on an "
                             "AprilTag cube, so an app that recognises cubes knows the beam's direction. Wire: cell plus to the laser's red lead, its white lead through the switch to "
                             "cell minus"),
    "mirror_holder": TileType("Mirror holder (acrylic disc)", "Objects", _mirror_holder,
                              f"slotted cradle along the diagonal that holds a real mirror upright: a laser-cut acrylic disc, "
                              f"Ø{MIRROR_DIAMETER:g} x {MIRROR_THICKNESS:g} mm, pressed in (crush ribs) or glued; its centre is "
                              f"{BEAM_HEIGHT:g} mm above the tile's top, its mid-plane through the tile's centre, facing +X and +Y; "
                              "an upright handle behind the disc (mirror side away from it) to move it without touching the "
                              f"mirror, its top {MIRROR_CAP:g} mm in two bands of colours of choice (a code to tell mirrors apart); a red (+X) and "
                              "a green (+Y) dot in the side walls at the bottom, as on an AprilTag cube, to line it up"),
    "mask_holder": TileType("Mask holder (reticle)", "Objects", _mirror_holder,
                            f"slotted cradle along the diagonal that holds a mirror (the {MIRROR_DIAMETER:g} x {MIRROR_THICKNESS:g} mm "
                            f"acrylic disc) with a mask against its face, like the reticle of an EUV machine, held there by "
                            f"the slot's rim, its bottom {MASK_LIFT:g} mm up so the disc is clamped also without a mask: a black "
                            f"{MASK[0]:g} x {MASK[1]:g} mm plate (0.5 mm thick by default) with square holes on a grid (5 x 4 cells of "
                            "6 mm, 0.7 mm bars, by default; the middle row, or the one below the middle, at the mirror's centre), so a beam is reflected only through the holes; facing +X and +Y; example "
                            "masks with random patterns are printed beside the tile, keyed (a thick top edge and a ledge above the rim at the front) so they go in only one way round; handle and AprilTag-cube dots as on the mirror holder"),
    "wafer_holder": TileType("Wafer holder", "Objects", _mirror_holder,
                             f"slotted cradle along Y that holds a wafer upright, facing +X (the beam comes in along -X), the "
                             f"target of the toy EUV machine: a printed white disc, Ø{MIRROR_DIAMETER:g} x {MIRROR_THICKNESS:g} mm "
                             f"like the acrylic mirror (it fits the same slot), with a grid of {WAFER_DIES[0]:g} mm dies inlaid in grey "
                             f"on its front, one centred where the beam aims ({BEAM_HEIGHT:g} mm above the tile's top), and a notch at "
                             "its top; printed face down beside the tile; crush ribs, handle and AprilTag-cube dots as on the mirror holder"),
    "tree": TileType("Tree", "Objects", _tree,
                     "fir tree standing on grass, three tiers of foliage on a trunk, with roots and pine cones"),
    "laser_set": TileType("Laser demo set", "Sets", _set_build,
                          "the toy EUV machine's pieces in one print: the laser holder, the mask holder (with its masks), the "
                          "wafer holder (with its wafer) and five mirror holders, each mirror's handle in its own colour code (" +
                          "; ".join(f"{i + 1}: {_code_text(code)}" for i, code in enumerate(LASER_SET_MIRRORS)) +
                          f"; the mask holder's {_code_text(LASER_SET_MASK)}, the wafer holder's {_code_text(LASER_SET_WAFER)}); "
                          "the settings of the separate holders apply (except the handle colours); square or rectangular tiles of at least 40 mm"),
    "connector_corners": TileType("Connector", "Special", _connector,
                                  f"sleeve to join a tile rigidly on top of a part of the same shape: "
                                  f"{CONNECTOR_HEIGHT:g} mm high, each tile goes in {CONNECTOR_SOCKET:g} mm from either side "
                                  f"and stops on a flat triangle in every inside corner ({CONNECTOR_CORNER:g} mm along each wall, "
                                  f"{CONNECTOR_STOP_HEIGHT:g} mm high), whose open edge is printed as a bridge "
                                  f"(a round one has {CONNECTOR_CIRCLE_STOPS} flat stops); "
                                  f"{CONNECTOR_BULGE:g} mm bulges inside the walls clamp the tiles, "
                                  "in the lower half on two opposite edges and in the upper half on two others. "
                                  "Wall thickness and clearance can be set"),
}


# Rough surfaces in the printed mesh (3MF, preview), per type: (amplitude mm, wavelength mm,
# mode), see cad_common/mesh_fuzz.py. "surface" roughens heights only (the tile stays flat
# underneath and straight at the sides); "object" roughens in all directions above the tile
# (the worn upright portal). Types not listed keep smooth, made-looking surfaces.
ROUGHNESS = {
    "earth": (0.35, 2.5, "surface"),
    "sand": (0.12, 3.0, "surface"),
    "grass": (0.2, 2.5, "surface"),
    "cobblestone": (0.45, 3.0, "surface"),
    "bricks": (0.12, 2.0, "surface"),
    "water": (0.15, 4.0, "surface"),
    "ice": (0.08, 3.0, "surface"),
    "lava": (0.25, 2.5, "surface"),
    "pit": (0.15, 2.5, "surface"),
    "portal": (0.15, 2.0, "surface"),
    "portal_upright": (0.35, 2.0, "both"),
    "rain": (0.15, 3.0, "surface"),
    "fire": (0.2, 2.5, "surface"),
    "weight": (0.3, 2.5, "surface"),
    "tree": (0.45, 2.0, "both"),  # bark and foliage rough in all directions, the grass in height
    "key": (0.2, 2.5, "surface"),
    "sea": (0.15, 4.0, "surface"),
    "dune": (0.12, 3.0, "surface"),
    "mountain": (0.4, 2.5, "both"),  # rock and snow rough in all directions, the grass in height
    "thunderstorm": (0.15, 3.0, "surface"),
    "bulb": (0.15, 2.5, "surface"),
    "ship": (0.15, 4.0, "surface"),  # like the water tile
    "bridge": (0.15, 3.0, "surface"),  # the banks and the river; the bridge stays smooth
    "bridge_arch": (0.15, 3.0, "surface"),
}

# Bodies that stay smooth above the tile's top face on a rough tile (only "surface" mode): a
# made object lying on rough ground. Below the top they get the same roughness as the ground
# they are set into, so the two still meet.
SMOOTH_ABOVE_TOP = {
    "key": ("gold", "white"),  # the key and the sparkles
    "bulb": ("yellow", "black", "steel"),  # the bulb and its socket (the yellow rays on the floor too)
    "ship": ("wood", "dark_brown", "white"),
    "bridge": ("grey", "brown"),
    "bridge_arch": ("dark_grey", "white", "red"),
    "thunderstorm": ("yellow",),  # the lightning bolt  # the ship and its sails (the white foam too); the waves are rough
}


# Gentle hills in the printed mesh (3MF, preview), per type: (amplitude mm, wavelength mm), see
# cad_common/mesh_fuzz.hills. They fade out towards the tile's edges, so tiles still meet level.
HILLS = {
    "earth": (0.6, 22.0),
    "sand": (0.6, 22.0),
    "grass": (0.6, 22.0),
    "cobblestone": (0.5, 22.0),
    "tree": (0.6, 22.0),
    "mountain": (0.6, 22.0),
}


DEFAULT_ROUGH_SIZE = 2.5  # mm, bump size for a type that is smooth unless asked
DEFAULT_HILL_SIZE = 22.0  # mm, hill size for a type that is flat unless asked


def roughness(p: TileParams) -> tuple[float, float, str] | None:
    """(amplitude mm, wavelength mm, mode) of the rough top, or None: the type's own
    (ROUGHNESS) unless the parameters say otherwise."""
    own = ROUGHNESS.get(p.tile_type)
    amp = p.rough_depth if p.rough_depth >= 0 else (own[0] if own else 0.0)
    size = p.rough_size if p.rough_size > 0 else (own[1] if own else DEFAULT_ROUGH_SIZE)
    return (amp, size, own[2] if own else "surface") if amp > 0 else None


def hilliness(p: TileParams) -> tuple[float, float] | None:
    """(amplitude mm, wavelength mm) of the gentle hills, or None (see roughness)."""
    own = HILLS.get(p.tile_type)
    amp = p.hill_height if p.hill_height >= 0 else (own[0] if own else 0.0)
    return (amp, own[1] if own else DEFAULT_HILL_SIZE) if amp > 0 else None


# --- Building ---

def validate(p: TileParams) -> None:
    if p.tile_type not in TILE_TYPES:
        raise ValueError(f"Unknown tile type '{p.tile_type}'; choose one of: {', '.join(TILE_TYPES)}.")
    if p.tile_type in SET_TYPES:
        if p.shape not in ("square", "rectangle"):
            raise ValueError("The laser demo set needs square or rectangular tiles (the laser holder does).")
        if p.count != 1:
            raise ValueError("A set is made one at a time.")
        if p.tag_cubes and p.shape != "square":
            raise ValueError("On AprilTag cubes the set needs square tiles (the cube's side is the tile's side).")
        for m in set_members(p):
            validate(m)
        return
    if p.shape not in SHAPES:
        raise ValueError(f"Unknown shape '{p.shape}'; choose one of: {', '.join(SHAPES)}.")
    if p.tag_cubes:
        raise ValueError("Only the laser demo set can stand on AprilTag cubes.")
    if p.tag_id >= 0:
        if p.tile_type not in MIRROR_TYPES + ("laser_holder",):
            raise ValueError("Only the holders can stand on an AprilTag cube.")
        if p.shape != "square" or p.thickness < p.size:
            raise ValueError("A holder on an AprilTag cube needs a square tile at least as thick as it is wide.")
        if p.tag_id > 29:
            raise ValueError("Tag16h5 ids go from 0 to 29.")
    if p.rough_depth > 2:
        raise ValueError("Roughness depth can be at most 2 mm.")
    if p.rough_size > 0 and not 0.5 <= p.rough_size <= 50:
        raise ValueError("Roughness size must be between 0.5 and 50 mm.")
    if p.hill_height > 5:
        raise ValueError("Hill height can be at most 5 mm.")
    if not 15 <= p.size <= 200:
        raise ValueError("Tile size must be between 15 and 200 mm.")
    if p.shape == "rectangle" and not 15 <= p.length <= 200:
        raise ValueError("Tile length must be between 15 and 200 mm.")
    if p.tile_type in CONNECTOR_TYPES:  # thickness and colour depth don't apply
        if not 0.4 <= p.wall <= 10:
            raise ValueError("Wall thickness must be between 0.4 and 10 mm.")
        if not 0 <= p.clearance <= 2:
            raise ValueError("Clearance must be between 0 and 2 mm.")
    elif p.thickness < 1.5:
        raise ValueError("Thickness must be at least 1.5 mm.")
    elif not 0.2 <= p.inlay_depth <= p.thickness - 1.0:
        raise ValueError("Colour depth must be at least 0.2 mm and leave at least 1 mm of base below it.")
    if p.base_colour and p.base_colour not in PALETTE:
        raise ValueError(f"Unknown base colour '{p.base_colour}'; choose one of: {', '.join(PALETTE)}.")
    if p.tile_type in MIRROR_TYPES:
        if not 0 <= p.mirror_rib <= 0.9:
            raise ValueError("Crush ribs must be between 0 (none: glue the plate) and 0.9 mm.")
        if p.tile_type == "mask_holder" and not 0 <= p.mask_count <= 6:
            raise ValueError("The number of masks must be between 0 and 6.")
        if p.tile_type == "mask_holder":
            if not 0 <= p.mask_fill <= 1:
                raise ValueError("The chance of a solid cell must be between 0 (all holes) and 1 (all solid); the centre row always alternates enough.")
            if not 0 <= p.mask_clearance <= 3.0:
                raise ValueError("The mask clearance must be between 0 and 3 mm.")
            if not 0.1 <= p.mask_thickness <= 3.0:
                raise ValueError("The mask thickness must be between 0.1 and 3 mm.")
            if not (1 <= p.mask_columns <= MASK_MAX_GRID[0] and 1 <= p.mask_rows <= MASK_MAX_GRID[1]):
                raise ValueError(f"The mask grid must be 1 to {MASK_MAX_GRID[0]} columns and 1 to {MASK_MAX_GRID[1]} rows.")
            hole = _mask_pitch(p) - p.mask_bar
            if p.mask_bar < 0.1 or hole < 0.2:
                raise ValueError(f"The bars must be at least 0.1 mm and leave holes of at least 0.2 mm "
                                 f"(the cells are {_mask_pitch(p):.2f} mm with this grid).")
        for colour in (p.mirror_colour, p.mirror_colour2):
            if colour not in PALETTE:
                raise ValueError(f"Unknown handle colour '{colour}'; choose one of: {', '.join(PALETTE)}.")
        low = _cradle_height(p.tile_type) + 3
        if p.mirror_handle != 0 and not low <= p.mirror_handle <= 150:
            raise ValueError(f"The handle must be 0 (none) or between {low:g} and 150 mm high.")
        c = Ctx(p, 0)
        if not all(c.inside(x, y, 0.5) for x, y in _mirror_cradle_corners(c)):
            raise ValueError("The holder's cradle and handle do not fit on this tile: make the tile larger "
                             f"(a square needs at least {35 if p.tile_type == 'mirror_holder' else 40} mm"
                             f"{', a circle or hexagon 48' if p.tile_type == 'mask_holder' else ''}).")
    if p.tile_type == "laser_holder":
        c = Ctx(p, 0)
        if not all(c.inside(x, y, 0.2) for x, y in _laser_housing_corners(c)):
            raise ValueError("The laser holder does not fit on this tile: it needs a square or rectangle of at least 40 mm.")
        if not -0.15 <= p.cell_rib <= 0.6:
            raise ValueError("The cell plug's ribs must press between -0.15 (none) and 0.6 mm into the slot's ends.")
        if not 0.3 <= p.cell_rib_width <= 3.0:
            raise ValueError("The cell plug's ribs must be between 0.3 and 3 mm wide.")
        if not 0 <= p.cover_gap <= 2.0:
            raise ValueError("The cover's gap must be between 0 and 2 mm.")
        if not 0 <= p.keycap_clearance <= 1.5:
            raise ValueError("The keycap's stem clearance must be between 0 and 1.5 mm.")
    if not 1 <= p.count <= MAX_COUNT:
        raise ValueError(f"Number of tiles must be between 1 and {MAX_COUNT}.")


def _meshable(shape) -> bool:
    """Whether every face can be meshed at the preview's and the 3MF file's tolerances (sloped
    sides of awkward shapes can give tiny faces that cannot)."""
    try:
        for tol, ang in ((0.01, 0.2), (0.02, 0.2)):  # the 3MF file's and the preview's
            tessellate(shape, tol, ang)  # the whole shape at once, as the exporters do
        return True
    except Exception:
        return False


def _raised(region: Sketch, height: float, taper: float, below: float = 0.0) -> list[Part]:
    """`region` as solids from `below` under the top face up to `height` above it, with the
    part above the top sloping inwards by `taper` degrees where the shape allows (a face that
    is too small for the slope, or whose slope cannot be meshed, keeps straight sides).
    Coordinates are relative to the top face."""
    if taper <= 0:
        return [Pos(0, 0, -below) * extrude(region, amount=below + height)]
    out = []
    for face in region.faces():
        straight = Pos(0, 0, -below) * extrude(face, amount=below + height)
        try:
            sloped = extrude(face, amount=height, taper=taper)
            if below > 0:
                sloped = _fuse([Pos(0, 0, -below) * extrude(face, amount=below), sloped])
            # Sloped sides of long curvy bands can give faces that cannot be meshed (no 3MF/preview).
            if sloped.is_valid and 0 < sloped.volume < straight.volume and _meshable(sloped):
                out.append(sloped)
                continue
        except Exception:
            pass
        out.append(straight)
    return out


def body_colour(label: str) -> str:
    """The colour (a PALETTE name) of a body labelled e.g. "green", "green (dot)" or "green 2"."""
    return label.split(" ")[0]


def _bodies(p: TileParams, seed: int, assembled: bool = False) -> dict[str, list[Part]]:
    """Solids of one tile centred on the origin (bottom at z = 0), by body: labelled with its
    colour, plus its name when it has one ("green (dot)") or a number when another unnamed body
    has that colour ("dark_brown 2"); see body_colour. Unrelated parts of one colour are separate bodies
    (each layer, the bottom body, each named edge inlay or loose part), so one can be given
    another filament in the slicer without the others.

    Each coloured piece is one solid from the bottom of its inlay up to its top; pieces of one
    colour are not fused together (a slicer treats touching parts of one body as one). Only
    the base is fused with raised parts in its own colour (e.g. cobbles), when that can still
    be meshed."""
    c = Ctx(p, seed, assembled)
    if p.tile_type in CONNECTOR_TYPES:
        return {CONNECTOR_COLOUR: [_connector_body(c)]}
    design = _design(c)
    top, depth = p.thickness, p.inlay_depth
    # Clip every region to the tile, and let later layers cover earlier ones.
    regions = []
    for layer in design.layers:
        r = layer.region
        regions.append(_sk(c.outline & r) if r is not None and r.faces() else None)
    for i in range(len(regions)):
        later = _union(regions[i + 1:])
        if regions[i] is not None and later is not None:
            regions[i] = _sk(regions[i] - later)
    # Bodies by (colour, name, number): unnamed parts get a body each (a new number), named
    # ones share theirs; labelled at the end.
    BASE = (design.base, "", 0)
    bodies: dict[tuple, list[Part]] = {BASE: []}

    def new_body(colour: str, name: str = "") -> list[Part]:
        return bodies.setdefault((colour, name, 0 if name else len(bodies) + 1), [])

    base_raised = []
    cuts = []
    for layer, region in zip(design.layers, regions):
        in_base = layer.color == design.base and not layer.apart
        parts = [] if in_base else new_body(layer.color, layer.name)
        placed = [Pos(0, 0, top) * s for s in layer.solids]
        if in_base:
            base_raised += placed
        else:
            parts += placed
            cuts += [s for s in placed if s.bounding_box().min.Z < top - 1e-6]  # e.g. sunk star points get room in the base
        if region is None or not region.faces():
            continue
        h = layer.height
        if in_base:
            if h < 0:  # a groove in the base
                cuts.append(Pos(0, 0, top + h) * extrude(region, amount=-h))
            elif h > 0:  # raised in the base colour, standing on the top face
                base_raised += [Pos(0, 0, top) * s for s in _raised(region, h, layer.taper)]
            continue
        if h > 0:  # the inlay and the raised part above it as one solid
            parts += [Pos(0, 0, top) * s for s in _raised(region, h, layer.taper, below=depth)]
        else:  # flush, or sunk by -h: an inlay `depth` thick
            z0 = top - depth + h
            parts.append(Pos(0, 0, z0) * extrude(region, amount=depth))
        z0 = top - depth + min(h, 0.0)
        cuts.append(Pos(0, 0, z0) * extrude(region, amount=top - z0))
    base = extrude(c.outline, amount=top)
    if cuts:
        base = base - cuts  # (Solid.cut keeps only one solid when the result has several)
    base = Part(base.wrapped)
    if base_raised:
        fused = None
        try:
            fused = _fuse([base] + base_raised)
        except Exception:
            pass
        if fused is not None and _meshable(fused):
            bodies[BASE] = [fused]
        else:
            log.info("game tile %s: base kept apart from its raised parts", p.tile_type)
            bodies[BASE] = [base] + base_raised
    else:
        bodies[BASE] = [base]
    # The bottom of the tile as a body of its own (base_colour), up to just below the lowest
    # visible point of the top (inlays, grooves, sunk parts), on a 0.2 mm layer.
    split = _base_split(p, design, min((s.bounding_box().min.Z for s in cuts), default=top))
    bottom = None
    if split:
        slab = Part(extrude(c.outline, amount=split).wrapped)
        bodies[BASE][0] = Part((bodies[BASE][0] - slab).wrapped)
        # The bottom body first, a body of its own (also when other parts have its colour, e.g.
        # white foam).
        bottom = (p.base_colour, "bottom", 0)
        bodies = {bottom: [slab], **bodies}
    for entry in design.edge:  # out of the base and the bottom body
        solid = entry[1]
        for owner in (BASE, bottom):
            if owner in bodies and bodies[owner]:
                bodies[owner][0] = Part((bodies[owner][0] - solid).wrapped)
        new_body(entry[0], entry[2] if len(entry) > 2 else "").append(solid)
    for entry in design.loose:
        new_body(entry[0], entry[2] if len(entry) > 2 else "").append(entry[1])
    # Labels: the colour with the body's name ("white (bottom)"), or unnamed the colour alone,
    # numbered when there are more ("grey", "grey 2").
    out, count = {}, {}
    for (colour, name, _), parts in bodies.items():
        if not parts:
            continue
        if name:
            label = f"{colour} ({name})"
        else:
            count[colour] = count.get(colour, 0) + 1
            label = colour if count[colour] == 1 else f"{colour} {count[colour]}"
        out[label] = parts
    return out


BASE_LAYER = 0.2  # mm; the bottom body ends on a multiple of this


def _base_split(p: TileParams, design: Design, lowest: float) -> float:
    """Height of the bottom body in base_colour (0: none): below `lowest` (the lowest point of
    the top) by at least one layer, on a layer boundary, and at least two layers thick."""
    if not p.base_colour or p.base_colour == design.base or p.tag_id >= 0:  # an AprilTag cube is all white
        return 0.0
    split = math.floor((lowest - BASE_LAYER) / BASE_LAYER + 1e-6) * BASE_LAYER
    return round(split, 3) if split >= 2 * BASE_LAYER - 1e-9 else 0.0


def _layout(p: TileParams) -> list[tuple[float, float]]:
    pts = outline_points(p)
    w, h = float(np.ptp(pts[:, 0])), float(np.ptp(pts[:, 1]))
    if p.tile_type == "mask_holder" and p.mask_count:  # its masks in a row beside each tile (+Y)
        h += GRID_SPACING + MASK[1]
        w = max(w, p.mask_count * (MASK[0] + GRID_SPACING) - GRID_SPACING)
    if p.tile_type == "wafer_holder":  # its wafer beside each tile (+Y)
        h += GRID_SPACING + MIRROR_DIAMETER
    if p.tile_type == "laser_holder":  # its cover beside each tile (+Y)
        h += GRID_SPACING + 2 * LASER_FRONT[1] + GRID_SPACING + 16.0  # and the cell's plug (-Y)
    n = 1
    while n * n < p.count:
        n += 1
    rows = math.ceil(p.count / n)
    out = []
    for i in range(p.count):
        row, col = divmod(i, n)
        out.append(((col - (n - 1) / 2) * (w + GRID_SPACING), ((rows - 1) / 2 - row) * (h + GRID_SPACING)))
    return out


def colors_used(p: TileParams) -> list[str]:
    """Colour names of the tile, base first (for the filament list)."""
    if p.tile_type in SET_TYPES:
        names = []
        for m in set_members(p):
            names += [n for n in colors_used(m) if n not in names]
        return names
    design = _design(Ctx(p, p.seed))
    names = [design.base]
    for layer in design.layers:
        if layer.color not in names and (layer.region is not None or layer.solids):
            names.append(layer.color)
    for name, *_ in design.edge + design.loose:
        if name not in names:
            names.append(name)
    if p.tile_type not in CONNECTOR_TYPES and p.tag_id < 0 and p.base_colour and p.base_colour != design.base:
        names = [p.base_colour] + [n for n in names if n != p.base_colour]
    return names


def _set_bodies(p: TileParams) -> list[dict[str, list[Part]]]:
    """The bodies of each member of a set (set_members), laid out for printing: in rows
    (SET_ROWS) from the back (+Y), side by side with GRID_SPACING between the parts' outlines
    (loose parts included), each row's fronts in line; the whole centred on the origin."""
    members = []
    for i, m in enumerate(set_members(p)):
        bodies = _bodies(m, p.seed * 1000 + i)
        boxes = [s.bounding_box() for solids in bodies.values() for s in solids]
        lo = (min(b.min.X for b in boxes), min(b.min.Y for b in boxes))
        hi = (max(b.max.X for b in boxes), max(b.max.Y for b in boxes))
        members.append((bodies, lo, hi))
    placed, y_top = [], 0.0
    start = 0
    for n in SET_ROWS:
        row = members[start:start + n]
        start += n
        depth = max(hi[1] - lo[1] for _, lo, hi in row)
        x = 0.0
        for bodies, lo, hi in row:  # each part's front at the row's front
            placed.append((bodies, x - lo[0], y_top - depth - lo[1]))
            x += hi[0] - lo[0] + GRID_SPACING
        y_top -= depth + GRID_SPACING
    # Each row centred on x = 0, the whole on y = 0.
    out, start = [], 0
    dy = -(y_top + GRID_SPACING) / 2
    for n in SET_ROWS:
        dx = -(sum(hi[0] - lo[0] for _, lo, hi in members[start:start + n]) + GRID_SPACING * (n - 1)) / 2
        for bodies, x, y in placed[start:start + n]:
            out.append({name: [Pos(x + dx, y + dy, 0) * s for s in solids] for name, solids in bodies.items()})
        start += n
    return out


def build_tiles(p: TileParams, assembled: bool = False) -> Compound:
    """All tiles in a grid, as one body per colour (labelled with the colour name); assembled:
    the laser holder's loose parts in place, with its bought parts (for the preview)."""
    validate(p)
    by_label: dict[str, list[Part]] = {}
    if p.tile_type in SET_TYPES:
        for bodies in _set_bodies(p):
            for name, solids in bodies.items():
                by_label.setdefault(name, []).extend(solids)
    else:
        for i, (x, y) in enumerate(_layout(p)):
            for name, solids in _bodies(p, p.seed * 1000 + i, assembled).items():
                by_label.setdefault(name, []).extend(Pos(x, y, 0) * s for s in solids)
    children = []
    for name, solids in by_label.items():
        body = Compound(children=[Part(s.wrapped) if not isinstance(s, Part) else s for s in solids])
        body.label, body.color = name, Color(*PALETTE[body_colour(name)])
        children.append(body)
    return Compound(children=children, label=f"game_tile_{p.tile_type}")


def mirror_discs(p: TileParams) -> Compound:
    """The acrylic discs standing in the mirror holders, as placed by build_tiles: for the
    preview only (they are bought, not printed)."""
    if p.tile_type not in MIRROR_TYPES:
        raise ValueError("Only the mirror, mask and wafer holders hold a mirror, mask or wafer.")
    validate(p)
    c = Ctx(p, p.seed)
    place = Pos(0, c.cy, p.thickness) * Rot(0, 0, _holder_angle(p.tile_type))
    if p.tile_type == "wafer_holder":  # the printed wafer standing in its slot
        disc, lines = _wafer()
        children = []
        for part, label, colour in ((disc, "wafer", "white"), (lines, "dies", "grey")):
            body = Compound(children=[Part((Pos(x, y, 0) * place * _wafer_standing() * part).wrapped) for x, y in _layout(p)])
            body.label, body.color = label, Color(*PALETTE[colour])
            children.append(body)
        return Compound(children=children, label="mirror")
    disc = place * (Pos(0, 0, BEAM_HEIGHT) * Cylinder(MIRROR_DIAMETER / 2, MIRROR_THICKNESS, rotation=(90, 0, 0)))
    discs = Compound(children=[Pos(x, y, 0) * disc for x, y in _layout(p)])
    discs.label, discs.color = "mirror", Color(0.8, 0.88, 0.93)
    children = [discs]
    if p.tile_type == "mask_holder" and p.mask_count:  # each tile's first mask (its pattern as printed) in front
        for i, (x, y) in enumerate(_layout(p)):
            body = Part((Pos(x, y, 0) * place * Pos(0, _mask_y(p), MASK_LIFT) * _mask(p, Ctx(p, p.seed * 1000 + i).rng)).wrapped)
            body.label, body.color = "mask", Color(*PALETTE["black"])
            children.append(body)
    return Compound(children=children, label="mirror")


def describe(p: TileParams, colors: list[str] | None = None) -> str:
    """A sentence about the tile; `colors` (colors_used) when already known, as working them
    out makes the whole design."""
    t = TILE_TYPES[p.tile_type]
    if p.shape == "rectangle":
        dims = f"{p.size:g} x {p.length:g} mm"
    elif p.shape == "hexagon":
        dims = f"{p.size:g} mm across the flats"
    elif p.shape == "circle":
        dims = f"{p.size:g} mm diameter"
    else:
        dims = f"{p.size:g} mm sides"
    n = f"{p.count} tiles" if p.count > 1 else "Tile"
    if p.tile_type in CONNECTOR_TYPES:
        n = f"{p.count} connectors" if p.count > 1 else "Connector"
        return (f"{n}: {t.description}; for {p.shape} tiles, {dims}: {p.wall:g} mm wall, {p.clearance:g} mm clearance, "
                f"so the outside is {p.clearance + p.wall:g} mm larger on every side. Print it standing as shown.")
    colors = colors if colors is not None else colors_used(p)
    if p.tile_type in SET_TYPES and p.tag_cubes:
        mirrors = LASER_SET_TAGS["mirror_holder"]
        return (f"{t.title}: {t.description}. Each holder stands on a {p.size:g} mm AprilTag cube, made in one piece with it "
                f"as high as the cube with a {p.thickness:g} mm tile on top in a connector ({cube_block_height(p):g} mm, so the beam "
                f"is {cube_block_height(p) + BEAM_HEIGHT:g} mm above the table, as with that stack; tag16h5, the tag on the four "
                f"sides, turned a quarter turn more on each; the id with red +X and green +Y arrows on the bottom): laser "
                f"{LASER_SET_TAGS['laser_holder']}, wafer {LASER_SET_TAGS['wafer_holder']}, reticle (mask) {LASER_SET_TAGS['mask_holder']}, "
                f"mirrors {mirrors[0]} to {mirrors[-1]} (in the order of their colours). "
                f"{len(colors)} colours: {', '.join(c.replace('_', ' ') for c in colors)}.")
    if p.tile_type in SET_TYPES:
        return (f"{t.title}: {t.description}; {p.shape}, {dims}, {p.thickness:g} mm thick. "
                f"{len(colors)} colours: {', '.join(c.replace('_', ' ') for c in colors)}.")
    bottom = (f" The bottom (below everything you see on top) is a body of its own in {p.base_colour.replace('_', ' ')}, "
              f"to save the scarcer colours." if colors[0] == p.base_colour and p.base_colour and p.tag_id < 0 else "")
    return (f"{n}: {t.title.lower()}, {t.description}; {p.shape}, {dims}, {p.thickness:g} mm thick. "
            f"{len(colors)} colours: {', '.join(c.replace('_', ' ') for c in colors)} (bottom first).{bottom}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Multicolour game tile (STEP)")
    ap.add_argument("--type", default="earth", choices=list(TILE_TYPES))
    ap.add_argument("--shape", default="square", choices=SHAPES)
    ap.add_argument("--size", type=float, default=40.0)
    ap.add_argument("--length", type=float, default=60.0, help="rectangle length (mm)")
    ap.add_argument("--thickness", type=float, default=4.0)
    ap.add_argument("--inlay-depth", type=float, default=0.6)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--wall", type=float, default=1.2, help="connector wall thickness (mm)")
    ap.add_argument("--clearance", type=float, default=0.1, help="connector clearance round the tile (mm)")
    ap.add_argument("--base-colour", default="white", help="colour of the tile's bottom body ('' = the tile's own)")
    ap.add_argument("--mirror-rib", type=float, default=0.32, help="mirror holder: crush ribs' height out of the slot's walls (mm)")
    ap.add_argument("--mirror-colour", default="blue", help="mirror holder: colour of the upper half of the handle's top 10 mm")
    ap.add_argument("--mirror-colour2", default="green", help="mirror holder: colour of the lower half of the handle's top 10 mm")
    ap.add_argument("--mirror-handle", type=float, default=40.0, help="mirror holder: the handle's top above the tile (mm; 0: none)")
    ap.add_argument("--mask-count", type=int, default=3, help="mask holder: example masks printed beside the tile")
    ap.add_argument("--mask-thickness", type=float, default=0.5, help="mask holder: the masks' thickness (mm)")
    ap.add_argument("--mask-columns", type=int, default=5, help="mask holder: the masks' grid, columns")
    ap.add_argument("--mask-rows", type=int, default=4, help="mask holder: the masks' grid, rows")
    ap.add_argument("--mask-fill", type=float, default=0.3, help="mask holder: chance that a mask cell is solid (0 to 1)")
    ap.add_argument("--mask-clearance", type=float, default=0.2, help="mask holder: play between the mask and the rim (mm)")
    ap.add_argument("--mask-bar", type=float, default=0.7, help="mask holder: the bars between the holes (mm)")
    ap.add_argument("--cell-rib", type=float, default=0.1, help="laser holder: the cell plug's ribs' interference (mm)")
    ap.add_argument("--cell-rib-width", type=float, default=1.0, help="laser holder: the cell plug's ribs' width (mm)")
    ap.add_argument("--cover-gap", type=float, default=0.5, help="laser holder: the cover's gap above the cradle (mm)")
    ap.add_argument("--keycap-clearance", type=float, default=0.3, help="laser holder: keycap stem smaller than the switch's opening (mm)")
    ap.add_argument("--out", default="game_tile.step")
    a = ap.parse_args()
    p = TileParams(a.type, a.shape, a.size, a.length, a.thickness, a.inlay_depth, a.count, a.seed, a.wall, a.clearance, a.base_colour,
                   mirror_rib=a.mirror_rib, mirror_handle=a.mirror_handle, mirror_colour=a.mirror_colour, mirror_colour2=a.mirror_colour2,
                   mask_count=a.mask_count, cell_rib=a.cell_rib, cell_rib_width=a.cell_rib_width, cover_gap=a.cover_gap,
                   keycap_clearance=a.keycap_clearance, mask_thickness=a.mask_thickness, mask_columns=a.mask_columns,
                   mask_rows=a.mask_rows, mask_bar=a.mask_bar, mask_clearance=a.mask_clearance, mask_fill=a.mask_fill)
    export_step(build_tiles(p), a.out)
    print(describe(p))
    print(f"Wrote {a.out}")


if __name__ == "__main__":
    main()
