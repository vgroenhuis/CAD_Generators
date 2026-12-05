"""
    Bit holder: a stand for 1/4" (6.35 mm) hex bits and the screwdrivers that take them.

    The bits stand upright in a round carousel at the front, a sector per size (all sectors the
    same angle), and are covered by a lid that turns on a pin in the middle; a window in the lid,
    one sector wide and open to the rim, shows one size at a time. One sector is left empty
    (`closed_sector`): turn the window over it and all bits are covered. Behind the carousel a
    taller block holds the screwdrivers upright in round holes: printed handles (two sizes, such
    as the Screwdriver Handle generator's 22 mm and 14 mm ones) bottom first, and bought
    screwdrivers (e.g. Wera) shaft first, their handles above the block. The lid doesn't cover
    the screwdrivers.

    Two parts, printed without supports:
      * the base, as it stands: a flat foot whose front is round around the carousel;
          - per size `bits` hexagonal holes (`hole_size` across flats, `hole_depth` deep) in rows
            on circles, as many to a row as fit (`web` between the holes at least); every sector
            the same, the rows of all sectors on the same circles;
          - the sizes' labels (`labels`) engraved radially between the pin and the bits, filled
            by a separate body (for a second colour; optional);
          - a post with a pin in the middle for the lid;
          - the screwdriver block, as high as its deepest hole needs, the holes in rows (the
            small ones in front, the bought screwdrivers at the back), as many to a row as fit
            the base's width;
      * the lid, upside down (its top on the bed): a disc over the bits' tops with a skirt
        round the bits down to just above the base, a hub that sits on the post round the pin,
        and the window.

    Can also be run standalone:  python bit_holder_app/bit_holder_model.py --out bit_holder.step
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass

from build123d import (
    Align, Axis, Circle, Color, Compound, Part, Polygon, Pos, Rectangle, RegularPolygon, Rot, chamfer, export_step, extrude,
    fillet,
)

from cad_common.text import printable_text

BASE_COLOUR = Color(0.35, 0.55, 0.82)
LID_COLOUR = Color(0.85, 0.35, 0.2)
LABEL_COLOUR = Color(0.95, 0.95, 0.95)
BIT_COLOUR = Color(0.55, 0.57, 0.6)
HANDLE_COLOUR = Color(0.3, 0.3, 0.32)

FLOOR = 1.2  # mm under the bit and screwdriver holes
LID_GAP = 1.0  # mm, the lid over the bits' tops and its skirt around them
SKIRT_GAP = 0.6  # mm between the skirt's bottom and the base
RIM = 1.0  # mm of base around the lid
PIN_CLEARANCE = 0.3  # mm on the diameter, the lid's hub on the pin
HUB_HEIGHT = 4.0  # mm, the lid's hub under the disc
HUB_WALL = 2.0  # mm around the pin
LABEL_GAP = 1.5  # mm between the post and the labels, and between the labels and the bits
HANDLE_GAP = 3.0  # mm between neighbouring screwdriver holes (their handles, for bought ones)
BLOCK_MARGIN = 2.5  # mm between the screwdriver holes and the block's sides
BACK_CORNER = 6.0  # mm, the base's back corners


@dataclass
class BitHolderParams:
    labels: str = "PH00, PH0, PH1, PH2, PH3, PZ1, PZ2, SL4.0, SL3.0"  # the sizes, a sector each
    bits: int = 8  # per size
    hole_size: float = 6.7  # mm across flats, for 6.35 mm (1/4") bits
    hole_depth: float = 10.0
    bit_length: float = 25.0  # the lid clears their tops
    web: float = 1.6  # mm between the bit holes, at least
    closed_sector: bool = True  # an empty sector, to close the lid over all bits
    lid_thickness: float = 2.0
    lid_wall: float = 1.6  # the skirt
    pin_diameter: float = 5.0
    post_diameter: float = 10.0
    font_size: float = 4.0
    label_depth: float = 0.6  # engraved (0: no labels)
    large_handles: int = 3
    large_diameter: float = 22.0  # printed handle (its largest diameter)
    small_handles: int = 3
    small_diameter: float = 14.0
    handle_clearance: float = 1.0  # on the diameter
    handle_depth: float = 25.0  # the printed handles' holes
    bought: int = 2  # screwdrivers stored shaft down, e.g. Wera
    bought_shaft: float = 11.0  # mm, their holes' diameter (the shaft or bit holder sleeve, plus clearance)
    bought_handle: float = 36.0  # mm, their handles' diameter: sets the spacing
    bought_depth: float = 30.0  # their holes' depth


# ---- layout ---------------------------------------------------------------------------------

def label_list(p: BitHolderParams) -> list[str]:
    return [s.strip() for s in p.labels.split(",") if s.strip()]


def sectors(p: BitHolderParams) -> int:
    return len(label_list(p)) + (1 if p.closed_sector else 0)


def sector_angle(p: BitHolderParams) -> float:
    """Degrees."""
    return 360.0 / sectors(p)


def hole_radius(p: BitHolderParams) -> float:
    """To the bit holes' corners."""
    return p.hole_size / math.sqrt(3)


def pitch(p: BitHolderParams) -> float:
    """Least distance between the bit holes' centres."""
    return 2 * hole_radius(p) + p.web


def _text(p: BitHolderParams, s: str):
    return printable_text(s, p.font_size, align=(Align.MIN, Align.CENTER))


def _text_length(p: BitHolderParams, s: str) -> float:
    bb = _text(p, s).bounding_box()
    return bb.max.X


def label_start(p: BitHolderParams) -> float:
    """Radius where the labels start: clear of the post, and where the sector is wide enough."""
    if p.label_depth <= 0:
        return p.post_diameter / 2
    theta = math.radians(sector_angle(p))
    return max(p.post_diameter / 2 + LABEL_GAP, (p.font_size + 1.0) / (2 * math.tan(theta / 2)) if theta < math.pi else 0.0)


def label_end(p: BitHolderParams) -> float:
    if p.label_depth <= 0 or not label_list(p):
        return p.post_diameter / 2
    return label_start(p) + max(_text_length(p, s) for s in label_list(p))


def _fits(r: float, theta: float, d: float) -> int:
    """How many holes at least d apart fit in a row at radius r across a sector of theta
    radians (the rows of the neighbouring sectors continuing at the same spacing)."""
    if d >= 2 * r:
        return 0
    return int(theta / (2 * math.asin(d / (2 * r))) + 1e-9)


def bit_rows(p: BitHolderParams) -> list[tuple[float, int, int]]:
    """Per row of a sector, from the middle out: its radius, how many holes fit in it (the
    angular spacing is sector / that) and how many it holds."""
    theta = math.radians(sector_angle(p))
    d = pitch(p)
    r = label_end(p) + LABEL_GAP + hole_radius(p)
    rows, left = [], p.bits
    while left > 0:
        k = _fits(r, theta, d)
        if k == 0:
            r += 0.5
            continue
        n = min(k, left)
        rows.append((r, k, n))
        left -= n
        r += d
    return rows


def bit_positions(p: BitHolderParams, sector: int) -> list[tuple[float, float, float]]:
    """(x, y, angle in degrees) of the holes of a sector; sector 0 points to the front (-Y), the
    others follow anticlockwise (seen from above)."""
    a0 = -90.0 + sector * sector_angle(p)
    out = []
    for r, k, n in bit_rows(p):
        step = sector_angle(p) / k
        for j in range(n):
            a = a0 + (j - (n - 1) / 2) * step
            out.append((r * math.cos(math.radians(a)), r * math.sin(math.radians(a)), a))
    return out


def bits_radius(p: BitHolderParams) -> float:
    """To the outermost bit holes' corners."""
    return bit_rows(p)[-1][0] + hole_radius(p)


def skirt_inner(p: BitHolderParams) -> float:
    return bits_radius(p) + LID_GAP


def lid_radius(p: BitHolderParams) -> float:
    return skirt_inner(p) + p.lid_wall


def carousel_radius(p: BitHolderParams) -> float:
    return lid_radius(p) + RIM


def base_height(p: BitHolderParams) -> float:
    """The carousel's top."""
    return FLOOR + p.hole_depth


def lid_bottom(p: BitHolderParams) -> float:
    """The underside of the lid's disc (in place)."""
    return base_height(p) + p.bit_length - p.hole_depth + LID_GAP


def block_height(p: BitHolderParams) -> float:
    depths = [p.handle_depth] if p.large_handles + p.small_handles else []
    if p.bought:
        depths.append(p.bought_depth)
    return FLOOR + max(depths) if depths else 0.0


def _handle_items(p: BitHolderParams) -> list[tuple[str, float, float, float]]:
    """(kind, hole diameter, spacing diameter, depth), in the order they're placed (front first)."""
    small = p.small_diameter + p.handle_clearance
    large = p.large_diameter + p.handle_clearance
    return ([("small", small, small, p.handle_depth)] * p.small_handles
            + [("large", large, large, p.handle_depth)] * p.large_handles
            + [("bought", p.bought_shaft, p.bought_handle, p.bought_depth)] * p.bought)


def handle_layout(p: BitHolderParams) -> tuple[float, float, list[tuple[str, float, float, float, float]]]:
    """The base's width, its back (y) and the screwdriver holes: (kind, x, y, hole diameter, depth)."""
    width = 2 * carousel_radius(p)
    items = _handle_items(p)
    if items:
        width = max(width, max(s for _, _, s, _ in items) + HANDLE_GAP + 2 * BLOCK_MARGIN)
    usable = width - 2 * BLOCK_MARGIN
    rows: list[list] = []
    for item in items:
        row_width = sum(s + HANDLE_GAP for _, _, s, _ in rows[-1]) if rows else 0
        if not rows or row_width + item[2] + HANDLE_GAP > usable + 1e-9:
            rows.append([])
        rows[-1].append(item)
    y = carousel_radius(p) + BLOCK_MARGIN - HANDLE_GAP / 2
    holes = []
    for row in rows:
        depth = max(s for _, _, s, _ in row) + HANDLE_GAP
        x = -sum(s + HANDLE_GAP for _, _, s, _ in row) / 2
        for kind, d, s, dep in row:
            holes.append((kind, x + (s + HANDLE_GAP) / 2, y + depth / 2, d, dep))
            x += s + HANDLE_GAP
        y += depth
    back = y + BLOCK_MARGIN - HANDLE_GAP / 2 if rows else carousel_radius(p) + BACK_CORNER
    return width, back, holes


# ---- checks ---------------------------------------------------------------------------------

def validate(p: BitHolderParams) -> None:
    names = label_list(p)
    if not 1 <= len(names) <= 24:
        raise ValueError("Give between 1 and 24 sizes (labels), separated by commas.")
    if any(len(s) > 8 for s in names):
        raise ValueError("A label can be at most 8 characters long.")
    if not 1 <= p.bits <= 40:
        raise ValueError("The number of bits per size must be between 1 and 40.")
    if not 3 <= p.hole_size <= 20:
        raise ValueError("The bit hole must be between 3 and 20 mm across flats.")
    if not 2 <= p.hole_depth <= 50:
        raise ValueError("The bit holes must be between 2 and 50 mm deep.")
    if not p.hole_depth < p.bit_length <= 150:
        raise ValueError("The bits must be longer than the holes are deep (and at most 150 mm).")
    if not 0.8 <= p.web <= 20:
        raise ValueError("The web between the bit holes must be between 0.8 and 20 mm.")
    if not 1.2 <= p.lid_thickness <= 10 or not 1.2 <= p.lid_wall <= 10:
        raise ValueError("The lid and its skirt must be between 1.2 and 10 mm thick.")
    if not 2 <= p.pin_diameter <= 20:
        raise ValueError("The pin must be between 2 and 20 mm across.")
    if not p.post_diameter >= p.pin_diameter + PIN_CLEARANCE + 2 * HUB_WALL - 0.01:
        raise ValueError(f"The post must be at least {p.pin_diameter + PIN_CLEARANCE + 2 * HUB_WALL:g} mm across "
                         "(the pin, and the lid's hub around it, sit on it).")
    if p.label_depth > 0:
        if not 2.5 <= p.font_size <= 15:
            raise ValueError("The font size must be between 2.5 and 15 mm.")
        if not 0.2 <= p.label_depth <= p.hole_depth:
            raise ValueError("The labels must be at least 0.2 mm deep (and at most as deep as the bit holes); 0: no labels.")
    elif p.label_depth < 0:
        raise ValueError("The label depth can't be negative.")
    if not (0 <= p.large_handles <= 20 and 0 <= p.small_handles <= 20 and 0 <= p.bought <= 20):
        raise ValueError("The numbers of screwdrivers must be between 0 and 20.")
    if p.large_handles and not 5 <= p.large_diameter <= 80 or p.small_handles and not 5 <= p.small_diameter <= 80:
        raise ValueError("The handles must be between 5 and 80 mm across.")
    if not 0 <= p.handle_clearance <= 5:
        raise ValueError("The handles' clearance must be between 0 and 5 mm.")
    if p.large_handles + p.small_handles and not 3 <= p.handle_depth <= 100:
        raise ValueError("The handles' holes must be between 3 and 100 mm deep.")
    if p.bought:
        if not 3 <= p.bought_shaft <= 40:
            raise ValueError("The bought screwdrivers' holes must be between 3 and 40 mm across.")
        if not p.bought_shaft <= p.bought_handle <= 80:
            raise ValueError("The bought screwdrivers' handles must be at least as wide as their holes (and at most 80 mm).")
        if not 3 <= p.bought_depth <= 150:
            raise ValueError("The bought screwdrivers' holes must be between 3 and 150 mm deep.")
    if carousel_radius(p) > 250:
        raise ValueError("The carousel would be more than 500 mm across: fewer sizes or bits.")


# ---- the parts ------------------------------------------------------------------------------

def _hex(p: BitHolderParams, x: float, y: float, a: float, size: float | None = None):
    r = (size or p.hole_size) / math.sqrt(3)
    return Pos(x, y) * Rot(0, 0, a) * RegularPolygon(r, 6)


def _labels(p: BitHolderParams):
    """The labels' outline (faces), radial along each sector's middle, reading outwards."""
    faces = []
    for i, s in enumerate(label_list(p)):
        a = -90.0 + i * sector_angle(p)
        faces.append(Rot(0, 0, a) * Pos(label_start(p), 0) * _text(p, s))
    return faces


def footprint(p: BitHolderParams):
    width, back, _ = handle_layout(p)
    front = carousel_radius(p)
    face = Pos(0, (back - front) / 2) * Rectangle(width, back + front)
    rf = min(front, width / 2 - 0.05)
    face = fillet(face.vertices().group_by(Axis.Y)[0], rf)
    face = fillet(face.vertices().group_by(Axis.Y)[-1], BACK_CORNER)
    return face


def build_base(p: BitHolderParams):
    """The base as it stands, carousel centred on the origin; and the labels' filling (or None)."""
    hb = base_height(p)
    base = extrude(footprint(p), amount=hb)
    width, back, holes = handle_layout(p)
    if holes:
        y0 = carousel_radius(p)
        block = Pos(0, (y0 + back) / 2) * Rectangle(width, back - y0)
        block = extrude(block, amount=block_height(p)) & extrude(footprint(p), amount=block_height(p))
        base = base + block
        base = base - [Pos(x, y, FLOOR + (block_height(p) - FLOOR - dep)) * extrude(Circle(d / 2), amount=dep + 1)
                       for _, x, y, d, dep in holes]
    cuts = [_hex(p, x, y, a) for s in range(len(label_list(p))) for x, y, a in bit_positions(p, s)]
    base = base - [Pos(0, 0, FLOOR) * extrude(c, amount=p.hole_depth + 1) for c in cuts]
    # The post, and the pin on it, up to just under the lid's top.
    top = lid_bottom(p) - HUB_HEIGHT
    base = base + Pos(0, 0, hb - 0.01) * extrude(Circle(p.post_diameter / 2), amount=top - hb + 0.01)
    pin = Pos(0, 0, top - 0.01) * extrude(Circle(p.pin_diameter / 2), amount=HUB_HEIGHT + p.lid_thickness - 0.4)
    base = base + chamfer(pin.edges().sort_by(Axis.Z)[-1], min(0.6, p.pin_diameter / 6))  # a lead-in for the hub
    filling = None
    if p.label_depth > 0:
        text = _labels(p)
        base = base - [Pos(0, 0, hb - p.label_depth) * extrude(t, amount=p.label_depth + 1) for t in text]
        filling = [Pos(0, 0, hb - p.label_depth) * extrude(t, amount=p.label_depth) for t in text]
    return base, filling


def build_lid(p: BitHolderParams, angle: float = 0.0):
    """The lid in place (closed onto the base), its window over the sector at `angle` degrees
    from the front (-Y), anticlockwise."""
    z0 = lid_bottom(p)
    rl, ri = lid_radius(p), skirt_inner(p)
    lid = Pos(0, 0, z0) * extrude(Circle(rl), amount=p.lid_thickness)
    zs = base_height(p) + SKIRT_GAP
    lid = lid + Pos(0, 0, zs) * extrude(Circle(rl) - Circle(ri), amount=z0 - zs + 0.01)
    hub = p.pin_diameter + PIN_CLEARANCE + 2 * HUB_WALL
    lid = lid + Pos(0, 0, z0 - HUB_HEIGHT) * extrude(Circle(hub / 2), amount=HUB_HEIGHT + 0.01)
    lid = lid - Pos(0, 0, z0 - HUB_HEIGHT - 1) * extrude(Circle((p.pin_diameter + PIN_CLEARANCE) / 2),
                                                          amount=HUB_HEIGHT + p.lid_thickness + 2)
    # The window: the sector, from the hub out, through the disc and the skirt.
    half = math.radians(sector_angle(p) / 2)
    far = rl * 2 + 10
    wedge = Polygon((0, 0), (-far * math.sin(half), -far * math.cos(half)), (far * math.sin(half), -far * math.cos(half)),
                    align=None)  # anticlockwise, so it extrudes up
    wedge = wedge - Circle(hub / 2 + 0.5)
    lid = lid - Rot(0, 0, angle) * Pos(0, 0, zs - 1) * extrude(wedge, amount=z0 - zs + p.lid_thickness + 2)
    return lid


def build_bits(p: BitHolderParams):
    """Plain hexagonal bits in every hole, for the page's assembled view (not in the files)."""
    solids = []
    for s in range(len(label_list(p))):
        for x, y, a in bit_positions(p, s):
            solids.append(Pos(0, 0, FLOOR) * extrude(_hex(p, x, y, a, 6.35), amount=p.bit_length))
    return solids


def build_bit_holder(p: BitHolderParams, assembled: bool = False) -> Compound:
    """Base and lid in print orientation side by side (the lid upside down, its top on the bed),
    or assembled: the lid in place, its window over the first size, and bits in the holes."""
    validate(p)
    base, filling = build_base(p)
    base = Part(base.wrapped)
    base.label, base.color = "base", BASE_COLOUR
    children = [base]
    if filling is not None:
        filling = Part(Compound([s for f in filling for s in f.solids()]).wrapped)
        filling.label, filling.color = "labels", LABEL_COLOUR
        children.append(filling)
    lid = build_lid(p)
    if assembled:
        bits = Part(Compound([s for b in build_bits(p) for s in b.solids()]).wrapped)
        bits.label, bits.color = "bits", BIT_COLOUR
        children.append(bits)
    else:
        width, _, _ = handle_layout(p)
        top = lid_bottom(p) + p.lid_thickness
        lid = Pos(width / 2 + lid_radius(p) + 10, 0, top) * Rot(180, 0, 0) * lid
    lid = Part(lid.wrapped)
    lid.label, lid.color = "lid", LID_COLOUR
    children.insert(1, lid)
    return Compound(children=children, label="bit_holder")


def build_bit_holder_assembled(p: BitHolderParams) -> Compound:
    """For the page's assembled view."""
    return build_bit_holder(p, assembled=True)


def describe(p: BitHolderParams) -> str:
    names = label_list(p)
    rows = bit_rows(p)
    width, back, holes = handle_layout(p)
    n = {k: sum(1 for h in holes if h[0] == k) for k in ("small", "large", "bought")}
    parts = []
    if n["large"]:
        parts.append(f"{n['large']} printed {p.large_diameter:g} mm handle{'s' if n['large'] != 1 else ''}")
    if n["small"]:
        parts.append(f"{n['small']} printed {p.small_diameter:g} mm handle{'s' if n['small'] != 1 else ''}")
    if n["bought"]:
        parts.append(f"{n['bought']} bought screwdriver{'s' if n['bought'] != 1 else ''} (shaft down, "
                     f"{p.bought_shaft:g} mm holes, {p.bought_depth:g} mm deep)")
    handles = (f"; behind it a {block_height(p):g} mm high block for " + ", ".join(parts)) if parts else ""
    closed = ", plus an empty one to close the lid over all bits" if p.closed_sector else ""
    return (f"{len(names)} sizes x {p.bits} bits = {len(names) * p.bits} bits in a carousel "
            f"{2 * carousel_radius(p):.0f} mm across: a {sector_angle(p):.1f} degree sector per size{closed}, "
            f"rows of {', '.join(str(nn) for _, _, nn in rows)} bits; holes {p.hole_size:g} mm across flats, "
            f"{p.hole_depth:g} mm deep{handles}. The base is {width:.0f} x {back + carousel_radius(p):.0f} mm. "
            f"The lid turns on the pin; its window shows one size. Print the base as it stands and the lid "
            f"upside down, without supports.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Bit holder with a turning lid (STEP)")
    d = BitHolderParams()
    for name, value in vars(d).items():
        if isinstance(value, bool):
            ap.add_argument(f"--{name.replace('_', '-')}", action=argparse.BooleanOptionalAction, default=value)
        else:
            ap.add_argument(f"--{name.replace('_', '-')}", type=type(value), default=value)
    ap.add_argument("--assembled", action="store_true", help="the lid in place, bits in the holes")
    ap.add_argument("--out", default="bit_holder.step")
    a = ap.parse_args()
    p = BitHolderParams(**{name: getattr(a, name) for name in vars(d)})
    export_step(build_bit_holder(p, a.assembled), a.out)
    print(describe(p))
    print(f"Wrote {a.out}")


if __name__ == "__main__":
    main()
