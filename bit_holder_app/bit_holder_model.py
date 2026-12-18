"""
    Bit holder: a stand for 1/4" (6.35 mm) hex bits and the screwdrivers that take them.

    The bits stand upright in a grid, a row per size (front to back; the first size at the
    back), the size's label engraved at both ends of the row, a screw head's icon (slotted,
    Phillips, Pozidriv) at both ends outside them. In front of them two rows of torx bits,
    and hex bits in front (`pair_bits` per size, the smallest left), each size's bits together
    with its label right under them, the row marked by its icon
    at both ends (and TX next to the torx ones). The base under the bits is as
    high as the screwdriver block, so the bits' tops are level with it. A lid hinged along the back edge
    covers them: it opens upwards, swinging back over the hinge, and rests open (leaning back
    on a ledge behind the hinge, about 110 degrees open). Beside the bits (to the right) a
    block holds screwdrivers upright in round holes, not covered by the lid: printed handles
    (two sizes, such as the Screwdriver Handle generator's 22 mm and 14 mm ones) bottom first,
    and bought screwdrivers (e.g. Wera) upright, the end of the handle in a socket. They stand
    in `handle_columns` columns, each from the back: the bought ones, the large handles, the
    small handles (dealt out over the columns in turn).

    Two parts, printed without supports, and a hinge pin:
      * the base, as it stands:
          - per size a row of `bits` hexagonal holes (`hole_size` across flats, `hole_depth`
            deep; their flats face their neighbours in the row), `web` between neighbours, with
            a round relief (`hole_relief` across) at each corner, as in the Screwdriver Handle's
            socket: a printed hexagon's corners come out rounded and a bit's are sharp; the sizes
            in `long_sizes` have longer bits: their holes are `long_extra` deeper;
          - the sizes' labels (`labels`), and icons, engraved, filled by a separate body (for a second
            colour; optional) that stands `label_raise` above the top;
          - behind the bits a ledge with the hinge's outer knuckles and the middle one;
          - the screwdriver block, as high as its deepest hole needs (and the bits' part as
            high), the holes in columns (each from the back: bought, large, small);
      * the lid, upside down (its top on the bed): a box over the bits (`bit_length` tall bits
        standing `hole_depth` deep) that rests on the base, with two knuckles at the back on
        45 degree gussets, and a lip at the front to lift it by;
        It closes to `lid_clearance` above the base. Magnets (glued in) in the front corners of
        both keep it closed: in the lid in a post in each corner, as high as its walls;
      * the hinge pin: a 2 mm rod (`hinge_pin`; or 1.75 mm filament), pushed through the knuckles
        from the side. The base's knuckles hold it tightly, the lid's turn on it.

    Can also be run standalone:  python bit_holder_app/bit_holder_model.py --out bit_holder.step
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass

from build123d import (
    Align, Box, Circle, Color, Compound, Face, Part, Plane, Polygon, Pos, Rectangle, RectangleRounded,
    RegularPolygon, Rot, Spline, Wire, export_step, extrude,
)

from cad_common.text import min_font_size, printable_text

BASE_COLOUR = Color(0.35, 0.55, 0.82)
LID_COLOUR = Color(0.95, 0.95, 0.95)  # white: the QR code needs a light background
LABEL_COLOUR = Color(0.95, 0.95, 0.95)
LID_MARK_COLOUR = Color(0.06, 0.06, 0.06)  # the QR code and the note on the lid's top
LID_TITLE_COLOUR = Color(0.85, 0.1, 0.08)  # the title above the QR code
LID_HEADING_COLOUR = Color(0.1, 0.3, 0.85)  # the heading above the title
BIT_COLOUR = Color(0.55, 0.57, 0.6)

FLOOR = 1.2  # mm under the bit and screwdriver holes
MARGIN = 1.5  # mm between the bits (and labels) and the lid's walls
LABEL_GAP = 2.0  # mm between a label and its row's first bit
LID_GAP = 1.0  # mm, the lid's top over the bits' tops
HINGE_GAP = 0.5  # mm between the lid's back wall and the knuckles; and between neighbouring knuckles
HINGE_INSET = 4.0  # mm, the hinge's ends from the lid's sides
KNUCKLES = 5  # base, lid, base, lid, base
LEDGE_EXTRA = 3.0  # mm of ledge beyond where the open lid rests on it
LIP = (24.0, 5.0, 2.5)  # mm, the lid's front lip: width, how far it stands out, thickness
SIDE_GAP = 1.5  # mm between the lid's side and the screwdriver block
HANDLE_GAP = 3.0  # mm between neighbouring screwdriver holes (their handles, for bought ones)
BLOCK_MARGIN = 2.5  # mm between the screwdriver holes and the block's sides
CORNER = 4.0  # mm, the base's vertical corners
MAGNET_WALL = 1.2  # mm round the magnets' holes


@dataclass
class BitHolderParams:
    labels: str = "SL4, SL3, PZ2, PZ1, PH3, PH2, PH1, PH0, PH00"  # the sizes, a row each
    bits: int = 10  # per size
    torx_sizes: str = "T10, T15, T20, T25, T30"  # a row in front of them, from left to right ("": none)
    hex_sizes: str = "1.5, 2, 2.5, 3, 4, 5, 6"  # the front row, from left to right ("": none)
    pair_bits: int = 2  # per size in the torx and hex rows
    pair_gap: float = 2.0  # mm between neighbouring sizes in those rows, on top of the web
    pair_font_size: float = 5.0  # mm, their labels (under each size's bits)
    icons: bool = True  # a screw head's icon at both ends of each row (slotted, Phillips, Pozidriv, torx, hex)
    hole_size: float = 6.7  # mm across flats, for 6.35 mm (1/4") bits
    hole_depth: float = 10.0
    hole_relief: float = 0.4  # mm, round reliefs at the holes' corners (across; 0: none): bits' corners are sharp, printed ones round
    bit_length: float = 25.0  # the lid clears their tops
    long_sizes: str = "PH0, PH00"  # sizes whose bits are longer ("": none)
    long_extra: float = 5.0  # mm they're longer: their holes are this much deeper, so the lid clears them too
    web: float = 1.6  # mm between neighbouring bit holes
    lid_thickness: float = 2.0
    lid_wall: float = 1.6
    lid_clearance: float = 0.2  # mm between the base's top and the closed lid (and its knuckles)
    magnet_diameter: float = 3.2  # mm, the holes for 3 x 2 mm magnets, glued in, in the front corners (0: none)
    magnet_depth: float = 2.2  # mm: the magnets don't stick out, also with glue under them
    hinge_pin: float = 2.0  # mm, a rod (or a piece of 1.75 mm filament)
    pin_fit: float = 0.0  # mm added to the pin's diameter in the base's knuckles (they hold it)
    pin_play: float = 0.0  # mm added in the lid's knuckles (they turn on it)
    font_size: float = 8.0
    label_depth: float = 0.6  # engraved (0: no labels)
    label_raise: float = 0.2  # mm the labels' filling stands above the top
    large_handles: int = 6
    large_diameter: float = 22.0  # printed handle (its largest diameter)
    small_handles: int = 4
    small_diameter: float = 14.0
    handle_clearance: float = 0.0  # on the diameter (the Screwdriver Handles are 0.2 mm under their nominal diameter)
    handle_depth: float = 30.0  # the printed handles' holes (as deep as the bought ones')
    bought: int = 2  # screwdrivers stored upright, handle down, e.g. Wera
    bought_socket: float = 22.0  # mm, their sockets' diameter (the handle's end, plus clearance)
    bought_handle: float = 22.0  # mm, their handles' diameter: sets the spacing
    bought_depth: float = 30.0  # their holes' depth
    handle_columns: int = 2  # each from the back: bought, large, small
    lid_url: str = "https://closer.ram.eemcs.utwente.nl/bits/"  # a QR code on the lid's top ("": none)
    lid_heading: str = "RaM screwdriver bits"  # blue, above the title ("": none)
    lid_title: str = "Read first"  # red, above the QR code
    lid_caption: str = "closer.ram.eemcs.utwente.nl/bits"  # black, below the QR code ("": none)
    lid_note: str = "screwed"  # black, on the inside of the lid's top (readable with the lid open)
    column_gap: float = 1.0  # mm between the lid and the first column, and between columns (their widest handles)


# ---- layout ---------------------------------------------------------------------------------

ICON_GAP = 1.5  # mm between a row's icon and its label
PAIR_LABEL_SPACE = 2.0  # mm between neighbouring sizes' labels in a torx or hex row, at least
PAIR_ROW_LABELS = {"torx": "TX"}  # next to the row's icons, at both ends
PAIR_LABEL_GAP = 0.8  # mm between a group's holes and its size's label below them
PAIR_ROW_GAP = 2.0  # mm between a torx or hex row's labels and the next row's holes


def label_list(p: BitHolderParams) -> list[str]:
    return [s.strip() for s in p.labels.split(",") if s.strip()]


def _split(s: str) -> list[str]:
    return [t.strip() for t in s.split(",") if t.strip()]


def icon_kind(label: str) -> str | None:
    """The screw head's icon for a size's label (by its letters), or None."""
    s = label.upper()
    for prefix, kind in (("PZ", "pozidriv"), ("PH", "phillips"), ("SL", "slotted"), ("TX", "torx"), ("T", "torx"),
                         ("HEX", "hex"), ("H", "hex")):
        if s.startswith(prefix):
            return kind
    return None


def hole_corners(p: BitHolderParams) -> float:
    """The bit holes across corners (front to back)."""
    return 2 * p.hole_size / math.sqrt(3)


def pitch_x(p: BitHolderParams) -> float:
    return p.hole_size + p.web


def pitch_y(p: BitHolderParams) -> float:
    return hole_corners(p) + p.web


def _text(p: BitHolderParams, s: str, size: float | None = None, align=(Align.MIN, Align.CENTER)):
    return printable_text(s, size or p.font_size, align=align)


_WIDTHS: dict = {}


def _text_width(s: str, size: float) -> float:
    key = (s, size)
    if key not in _WIDTHS:
        _WIDTHS[key] = printable_text(s, size, align=(Align.MIN, Align.CENTER)).bounding_box().size.X
    return _WIDTHS[key]


def extra_depth(p: BitHolderParams, size: str) -> float:
    """How much deeper a size's holes are (for longer bits)."""
    return p.long_extra if size.upper() in [s.upper() for s in _split(p.long_sizes)] else 0.0


def magnet_inset(p: BitHolderParams) -> float:
    """The magnets' centres from the lid's outside (front and side): MAGNET_WALL from its sides
    and from its rounded corner."""
    r = p.magnet_diameter / 2 + MAGNET_WALL
    return max(r, CORNER - (CORNER - r) / math.sqrt(2))


def magnet_positions(p: BitHolderParams) -> list[tuple[float, float]]:
    """In the lid's front corners (the hinge holds the back)."""
    if p.magnet_diameter <= 0:
        return []
    w, d, _ = lid_size(p)
    c = magnet_inset(p)
    return [(-w / 2 + c, -d / 2 + c), (w / 2 - c, -d / 2 + c)]


def labelled(p: BitHolderParams) -> bool:
    return p.label_depth > 0


def pair_rows(p: BitHolderParams) -> list[tuple[str, list[str]]]:
    """The torx and hex rows in front (from the back): (icon, sizes from left to right)."""
    return [(kind, sizes) for kind, sizes in (("torx", _split(p.torx_sizes)), ("hex", _split(p.hex_sizes))) if sizes]


_LAYOUTS: dict = {}


def layout(p: BitHolderParams) -> dict:
    """Where everything under the lid goes, the lid centred on the origin:
      rows: per row (from the back) a dict with 'holes' [(x, y)], 'icons' [(kind, x, y)],
            'extra' [mm deeper, per hole] and 'texts' [(text, x, y, size, align)];
      w, d: the lid's outside width and depth."""
    key = tuple(vars(p).values())
    if key in _LAYOUTS:
        return _LAYOUTS[key]
    lab = labelled(p)
    hc = hole_corners(p)
    icon = p.font_size if lab and p.icons else 0.0
    icon_gap = ICON_GAP if icon else 0.0
    names = label_list(p)
    text_w = max((_text_width(s, p.font_size) for s in names), default=0.0) if lab else 0.0
    # The plain rows: icon, label, the bits, the label again, the icon again.
    left_w = icon + icon_gap + text_w + LABEL_GAP if lab else 0.0
    grid_w = (p.bits - 1) * pitch_x(p) + p.hole_size
    plain_w = left_w + grid_w + (LABEL_GAP + text_w + icon_gap + icon if lab else 0.0) if names else 0.0
    # The torx and hex rows: the icon, then per size a group of bits with its label below.
    pairs = pair_rows(p)
    group_in = (p.pair_bits - 1) * pitch_x(p) + p.hole_size

    def pair_left(kind):  # the icon and the row's label, if any
        t = PAIR_ROW_LABELS.get(kind) if lab else None
        return (icon + icon_gap + _text_width(t, p.font_size) if t else icon) + LABEL_GAP if icon or t else 0.0

    def group_w(sizes):
        widest = max((_text_width(s, p.pair_font_size) for s in sizes), default=0.0) if lab else 0.0
        return max(group_in, widest)

    def group_pitch(sizes):  # the same for the whole row
        gw = group_w(sizes)
        return max(group_in + p.web + p.pair_gap, gw + PAIR_LABEL_SPACE if gw > group_in else 0.0)

    def span(sizes):
        return (len(sizes) - 1) * group_pitch(sizes) + group_w(sizes)

    W = max([plain_w] + [2 * pair_left(k) + span(sz) for k, sz in pairs])
    rows = []
    y = 0.0  # from the back (the top of the content) down
    for i, s in enumerate(names):
        yc = -(hc / 2 + i * pitch_y(p))
        x0 = left_w
        texts = []
        if lab:
            texts = [(s, icon + icon_gap, yc, p.font_size, (Align.MIN, Align.CENTER)),
                     (s, W - icon - icon_gap, yc, p.font_size, (Align.MAX, Align.CENTER))]  # right-aligned
        kind = icon_kind(s)
        icons = []
        if icon and kind:
            icons = [(kind, icon / 2, yc), (kind, W - icon / 2, yc)]  # the right ones in a column at the edge
        rows.append({"holes": [(x0 + p.hole_size / 2 + j * pitch_x(p), yc) for j in range(p.bits)],
                     "extra": [extra_depth(p, s)] * p.bits, "icons": icons, "texts": texts})
        y = yc - hc / 2
    for k, (kind, sizes) in enumerate(pairs):
        # below the previous row's labels (a torx or hex row's), or its holes
        top = y - ((PAIR_ROW_GAP if lab else p.web + p.hole_relief) if k else (p.web + p.hole_relief) if names else 0.0)
        hole_band = hc + p.hole_relief
        yc = top - hole_band / 2
        ly = yc - hole_band / 2 - PAIR_LABEL_GAP - p.pair_font_size / 2
        bottom = (ly - p.pair_font_size / 2) if lab else (yc - hole_band / 2)
        gw = group_w(sizes)
        x = max(pair_left(kind), (W - span(sizes)) / 2)  # centred under the plain rows' bits
        holes, texts, extra = [], [], []
        for s in sizes:
            xc = x + gw / 2
            holes += [(xc + (j - (p.pair_bits - 1) / 2) * pitch_x(p), yc) for j in range(p.pair_bits)]
            extra += [extra_depth(p, s)] * p.pair_bits
            if lab:
                texts.append((s, xc, ly, p.pair_font_size, (Align.CENTER, Align.CENTER)))
            x += group_pitch(sizes)
        ym = (top + bottom) / 2
        if lab and kind in PAIR_ROW_LABELS:
            texts += [(PAIR_ROW_LABELS[kind], icon + icon_gap, ym, p.font_size, (Align.MIN, Align.CENTER)),
                      (PAIR_ROW_LABELS[kind], W - icon - icon_gap, ym, p.font_size, (Align.MAX, Align.CENTER))]
        icons = [(kind, icon / 2, ym), (kind, W - icon / 2, ym)] if icon else []
        rows.append({"holes": holes, "extra": extra, "icons": icons, "texts": texts})
        y = bottom
    D = -y + _magnet_room(p, rows, W, -y)
    w = 2 * (p.lid_wall + MARGIN) + W
    d = 2 * (p.lid_wall + MARGIN) + D
    ox, oy = -w / 2 + p.lid_wall + MARGIN, d / 2 - p.lid_wall - MARGIN
    for r in rows:
        r["holes"] = [(ox + a, oy + b) for a, b in r["holes"]]
        r["icons"] = [(k, ox + a, oy + b) for k, a, b in r["icons"]]
        r["texts"] = [(t, ox + a, oy + b, sz, al) for t, a, b, sz, al in r["texts"]]
    out = {"rows": rows, "w": w, "d": d}
    if len(_LAYOUTS) > 64:
        _LAYOUTS.clear()
    _LAYOUTS[key] = out
    return out


def _magnet_room(p: BitHolderParams, rows: list[dict], W: float, D: float) -> float:
    """mm to add in front of the rows so the bits, icons and labels clear the magnets' posts in
    the lid's front corners (usually none: the corners are free)."""
    if p.magnet_diameter <= 0:
        return 0.0
    c = magnet_inset(p) - p.lid_wall - MARGIN  # the magnet's centre, in from the content's corner
    post = p.magnet_diameter / 2 + MAGNET_WALL + 0.3
    room = 0.0

    def clear(x0, x1, front, r):  # x from the left, the front edge of what's there (above the content's front), both corners
        nonlocal room
        dx = max(0.0, min(x0, W - x1) - c)
        if dx < post + r:
            room = max(room, c + math.sqrt((post + r) ** 2 - dx ** 2) - front)

    for row in rows:
        for x, y in row["holes"]:
            clear(x, x, D + y, hole_corners(p) / 2)
        for _, x, y in row["icons"]:
            clear(x, x, D + y, p.font_size / 2)
        for t, x, y, size, align in row["texts"]:
            tw = _text_width(t, size)
            x0 = {Align.MIN: x, Align.CENTER: x - tw / 2, Align.MAX: x - tw}[align[0]]
            clear(x0, x0 + tw, D + y - size / 2, 0.0)
    return room


def lid_size(p: BitHolderParams) -> tuple[float, float, float]:
    """The lid's outside: width (X), depth (Y) and height over the base (Z)."""
    lay = layout(p)
    h = p.bit_length - p.hole_depth + LID_GAP + p.lid_thickness
    return lay["w"], lay["d"], h


def base_height(p: BitHolderParams) -> float:
    """The base's top under the bits and the lid: level with the screwdriver block's top."""
    return max(FLOOR + p.hole_depth + max(e for r in layout(p)["rows"] for e in r["extra"]), block_height(p))


def lid_bottom(p: BitHolderParams) -> float:
    """The closed lid's rim."""
    return base_height(p) + p.lid_clearance


def bit_holes(p: BitHolderParams) -> list[tuple[float, float, float]]:
    """Every bit hole: x, y, and how much deeper it is (for a longer bit)."""
    return [(x, y, e) for r in layout(p)["rows"] for (x, y), e in zip(r["holes"], r["extra"])]


def bit_positions(p: BitHolderParams) -> list[tuple[float, float]]:
    """Every bit hole's centre."""
    return [h for r in layout(p)["rows"] for h in r["holes"]]


def knuckle_radius(p: BitHolderParams) -> float:
    return max(3.5, (p.hinge_pin + max(p.pin_play, p.pin_fit)) / 2 + 1.6)


def hinge_axis(p: BitHolderParams) -> tuple[float, float]:
    """(y, z) of the hinge's axis (along X)."""
    _, d, _ = lid_size(p)
    k = knuckle_radius(p)
    return d / 2 + HINGE_GAP + k, lid_bottom(p) + k


def open_angle(p: BitHolderParams) -> float:
    """Degrees: the open lid rests on the ledge with its top's back edge."""
    k = knuckle_radius(p)
    _, _, h = lid_size(p)
    a, b = k + HINGE_GAP, h - k  # the top's back edge, in front of and above the axis
    # (a sin t + b cos t) = -(k + clearance): where it comes down to the ledge
    r, phi = math.hypot(a, b), math.atan2(a, b)
    return math.degrees(phi + math.acos(-(k + p.lid_clearance) / r))


def ledge_back(p: BitHolderParams) -> float:
    """y of the base's back."""
    k = knuckle_radius(p)
    _, _, h = lid_size(p)
    t = math.radians(open_angle(p))
    reach = -(k + HINGE_GAP) * math.cos(t) + (h - k) * math.sin(t)  # behind the axis, where it rests
    return hinge_axis(p)[0] + max(reach, k) + LEDGE_EXTRA


def knuckle_spans(p: BitHolderParams) -> list[tuple[float, float, str]]:
    """(x from, x to, 'base' or 'lid') of the knuckles."""
    w, _, _ = lid_size(p)
    length = w - 2 * HINGE_INSET
    seg = (length - (KNUCKLES - 1) * HINGE_GAP) / KNUCKLES
    x = -length / 2
    out = []
    for i in range(KNUCKLES):
        out.append((x, x + seg, "base" if i % 2 == 0 else "lid"))
        x += seg + HINGE_GAP
    return out


def block_height(p: BitHolderParams) -> float:
    depths = [p.handle_depth] if p.large_handles + p.small_handles else []
    if p.bought:
        depths.append(p.bought_depth)
    return FLOOR + max(depths) if depths else 0.0


def _handle_items(p: BitHolderParams) -> list[tuple[str, float, float, float]]:
    """(kind, hole diameter, spacing diameter, depth), in the order they're placed."""
    small = p.small_diameter + p.handle_clearance
    large = p.large_diameter + p.handle_clearance
    return ([("small", small, small, p.handle_depth)] * p.small_handles
            + [("large", large, large, p.handle_depth)] * p.large_handles
            + [("bought", p.bought_socket, p.bought_handle, p.bought_depth)] * p.bought)


def base_extent(p: BitHolderParams) -> tuple[float, float, float, float]:
    """The base's left, right, front and back (further than the lid's when the screwdriver
    columns are longer)."""
    w, d, _ = lid_size(p)
    right, front, back = w / 2, -d / 2, ledge_back(p)
    holes = handle_layout(p)
    if holes:
        edge = BLOCK_MARGIN - HANDLE_GAP / 2
        right = max(x + s / 2 for _, x, _, _, _, s in holes) + edge
        front = min(front, min(y - s / 2 for _, _, y, _, _, s in holes) - edge)
        back = max(back, max(y + s / 2 for _, _, y, _, _, s in holes) + edge)
    return -w / 2, right, front, back


def handle_layout(p: BitHolderParams) -> list[tuple[str, float, float, float, float, float]]:
    """The screwdriver holes: (kind, x, y, hole diameter, depth, spacing diameter), in
    `handle_columns` columns from left to right, each from the back: the bought screwdrivers,
    the large handles, the small ones (each kind dealt out over the columns in turn). The
    columns are centred on the base's depth."""
    w, d, _ = lid_size(p)
    items = _handle_items(p)
    if not items:
        return []
    n = max(1, min(p.handle_columns, len(items)))
    cols: list[list] = [[] for _ in range(n)]
    for kind in ("bought", "large", "small"):  # from the back
        for i, item in enumerate(it for it in items if it[0] == kind):
            cols[i % n].append(item)
    cols = [c for c in cols if c]
    x = w / 2 + p.column_gap
    mid = (-d / 2 + ledge_back(p)) / 2
    holes = []
    for col in cols:
        cw = max(s for _, _, s, _ in col)
        y = mid + sum(s + HANDLE_GAP for _, _, s, _ in col) / 2  # the column's back
        for kind, dia, s, dep in col:
            holes.append((kind, x + cw / 2, y - (s + HANDLE_GAP) / 2, dia, dep, s))
            y -= s + HANDLE_GAP
        x += cw + p.column_gap
    return holes


# ---- checks ---------------------------------------------------------------------------------

def validate(p: BitHolderParams) -> None:
    names = label_list(p)
    if not len(names) <= 30:
        raise ValueError("Give at most 30 sizes (labels), separated by commas.")
    if any(len(s) > 8 for s in names):
        raise ValueError("A label can be at most 8 characters long.")
    for what, sizes in (("torx", _split(p.torx_sizes)), ("hex", _split(p.hex_sizes))):
        if len(sizes) > 20:
            raise ValueError(f"Give at most 20 {what} sizes.")
        if any(len(s) > 5 for s in sizes):
            raise ValueError(f"A {what} size's label can be at most 5 characters long.")
    if not names and not pair_rows(p):
        raise ValueError("Give at least one size (a row of bits).")
    if not 1 <= p.pair_bits <= 10:
        raise ValueError("The bits per torx and hex size must be between 1 and 10.")
    if not 1 <= p.bits <= 40:
        raise ValueError("The number of bits per size must be between 1 and 40.")
    if not 3 <= p.hole_size <= 20:
        raise ValueError("The bit hole must be between 3 and 20 mm across flats.")
    if not 2 <= p.hole_depth <= 50:
        raise ValueError("The bit holes must be between 2 and 50 mm deep.")
    if not p.hole_depth < p.bit_length <= 150:
        raise ValueError("The bits must be longer than the holes are deep (and at most 150 mm).")
    if len(_split(p.long_sizes)) > 50 or not 0 <= p.long_extra <= 50:
        raise ValueError("The longer bits can be at most 50 mm longer (and at most 50 sizes).")
    if not 0 <= p.pair_gap <= 30:
        raise ValueError("The extra gap between the torx and hex sizes must be between 0 and 30 mm.")
    if not 0 <= p.lid_clearance <= 2:
        raise ValueError("The clearance under the lid must be between 0 and 2 mm.")
    if p.magnet_diameter and not 1 <= p.magnet_diameter <= 12:
        raise ValueError("The magnets' holes must be between 1 and 12 mm across (0: no magnets).")
    if p.magnet_diameter and not 0.5 <= p.magnet_depth <= min(p.bit_length - p.hole_depth + LID_GAP - 1, p.hole_depth):
        raise ValueError("The magnets' holes must be at least 0.5 mm deep, and less deep than the bits' holes and the lid's inside.")
    if not 0.8 <= p.web <= 20:
        raise ValueError("The web between the bit holes must be between 0.8 and 20 mm.")
    if not 0 <= p.hole_relief <= min(2.0, p.web - 0.6):
        raise ValueError(f"The corner reliefs must be between 0 (none) and {min(2.0, p.web - 0.6):g} mm across "
                         "(they leave at least 0.6 mm of web).")
    if not 1.2 <= p.lid_thickness <= 10 or not 1.2 <= p.lid_wall <= 10:
        raise ValueError("The lid's top and walls must be between 1.2 and 10 mm thick.")
    if not 1 <= p.hinge_pin <= 6:
        raise ValueError("The hinge pin must be between 1 and 6 mm across.")
    if not -0.5 <= p.pin_fit <= 1 or not -0.5 <= p.pin_play <= 1:
        raise ValueError("The hinge pin's clearances must be between -0.5 and 1 mm.")
    if p.label_depth > 0:
        if not 2.5 <= p.font_size <= 15:
            raise ValueError("The font size must be between 2.5 and 15 mm.")
        if pair_rows(p) and not min_font_size() <= p.pair_font_size <= 15:
            raise ValueError(f"The torx and hex sizes' font must be between {min_font_size():.1f} mm (thinner strokes "
                             "don't print) and 15 mm.")
        if p.font_size > pitch_y(p):
            raise ValueError(f"The font size can be at most {pitch_y(p):.1f} mm (the rows' spacing).")
        if not 0.2 <= p.label_depth <= p.hole_depth:
            raise ValueError("The labels must be at least 0.2 mm deep (and at most as deep as the bit holes); 0: no labels.")
        if not 0 <= p.label_raise <= 2:
            raise ValueError("The labels can stand between 0 (flush) and 2 mm above the top.")
        if p.label_raise >= LID_GAP + p.bit_length - p.hole_depth:
            raise ValueError("The raised labels would reach the lid.")
    elif p.label_depth < 0:
        raise ValueError("The label depth can't be negative.")
    w, _, h = lid_size(p)
    if (w - 2 * HINGE_INSET - (KNUCKLES - 1) * HINGE_GAP) / KNUCKLES < 3:
        raise ValueError("The lid is too narrow for its hinge: more bits per size.")
    if h - knuckle_radius(p) < 2 * knuckle_radius(p) + 3:
        raise ValueError("The lid is too low for its hinge: longer bits or shallower holes.")
    if not (0 <= p.large_handles <= 20 and 0 <= p.small_handles <= 20 and 0 <= p.bought <= 20):
        raise ValueError("The numbers of screwdrivers must be between 0 and 20.")
    if not 0 <= p.column_gap <= 50:
        raise ValueError("The gap between the screwdriver columns must be between 0 and 50 mm.")
    if not 1 <= p.handle_columns <= 10:
        raise ValueError("The screwdrivers' columns must be between 1 and 10.")
    if p.large_handles and not 5 <= p.large_diameter <= 80 or p.small_handles and not 5 <= p.small_diameter <= 80:
        raise ValueError("The handles must be between 5 and 80 mm across.")
    if not 0 <= p.handle_clearance <= 5:
        raise ValueError("The handles' clearance must be between 0 and 5 mm.")
    if p.large_handles + p.small_handles and not 3 <= p.handle_depth <= 100:
        raise ValueError("The handles' holes must be between 3 and 100 mm deep.")
    if p.bought:
        if not 3 <= p.bought_socket <= 40:
            raise ValueError("The bought screwdrivers' sockets must be between 3 and 40 mm across.")
        if not p.bought_socket <= p.bought_handle <= 80:
            raise ValueError("The bought screwdrivers' handles must be at least as wide as their sockets (and at most 80 mm).")
        if not 3 <= p.bought_depth <= 150:
            raise ValueError("The bought screwdrivers' holes must be between 3 and 150 mm deep.")
    if len(p.lid_url) > 300 or len(p.lid_title) > 30 or len(p.lid_note) > 40 or len(p.lid_caption) > 60 or len(p.lid_heading) > 30:
        raise ValueError("The lid's QR code link can be at most 300 characters, its heading and title 30, its caption 60 and its note 40.")
    if p.lid_url.strip() or p.lid_heading.strip() or p.lid_title.strip() or p.lid_note.strip() or p.lid_caption.strip():
        lay = lid_marks_layout(p)
        if lay["n"] and lay["module"] < 0.8:
            raise ValueError("The QR code doesn't fit on the lid with modules of at least 0.8 mm: a shorter link, "
                             "or a larger lid (more bits or sizes).")
        wl = lid_size(p)[0] - 2 * LID_MARK_MARGIN
        if p.lid_note.strip() and p.lid_thickness < 2 * LID_MARK_DEPTH + 0.4:
            raise ValueError(f"The lid's top must be at least {2 * LID_MARK_DEPTH + 0.4:g} mm thick for the text inside it.")
        for s, size in ((p.lid_heading.strip(), LID_TITLE_SIZE), (p.lid_title.strip(), LID_TITLE_SIZE), (p.lid_caption.strip(), LID_CAPTION_SIZE),
                        (p.lid_note.strip(), LID_NOTE_SIZE)):
            if s and printable_text(s, size).bounding_box().size.X > wl:
                raise ValueError(f"The lid text '{s}' is wider than the lid: make it shorter.")
    left, right, front, back = base_extent(p)
    if max(right - left, back - front) > 600:
        raise ValueError("The holder would be more than 600 mm long: fewer sizes, bits or screwdrivers.")


# ---- the parts ------------------------------------------------------------------------------

def _hex(p: BitHolderParams, x: float, y: float, size: float | None = None):
    """A hexagon with flats facing +-X."""
    return Pos(x, y) * Rot(0, 0, 30) * RegularPolygon((size or p.hole_size) / math.sqrt(3), 6)


def _bit_hole(p: BitHolderParams, x: float, y: float):
    """A bit hole's outline: the hexagon and a round relief centred on each corner."""
    hole = _hex(p, x, y)
    if p.hole_relief > 0:
        r = p.hole_size / math.sqrt(3)
        for k in range(6):
            a = math.radians(30 + 60 * k)
            hole = hole + Pos(x + r * math.cos(a), y + r * math.sin(a)) * Circle(p.hole_relief / 2)
    return hole


def _icon(kind: str, size: float):
    """A screw head's icon, `size` across, centred on the origin: what is filled (in the labels'
    colour) as a face."""
    r = size / 2
    if kind in ("slotted", "phillips", "pozidriv"):
        icon = Circle(r)
        if kind == "slotted":
            return icon - Rectangle(0.72 * size, 0.2 * size)
        arm, t = 0.66 * size, 0.22 * size
        icon = icon - Rectangle(arm, t) - Rectangle(t, arm)
        if kind == "pozidriv":
            for a in (45, -45):
                icon = icon - Rot(0, 0, a) * Rectangle(0.64 * size, 0.09 * size)
        return icon
    line = 0.13 * size
    if kind == "hex":
        return RegularPolygon(r, 6) - RegularPolygon(r - line / math.cos(math.pi / 6), 6)
    # torx: a disc with the six-lobed socket cut out (a lobe pointing up), like the reference
    # icon: a smooth star, its radius between 0.49 r (valleys) and 0.83 r (tips)
    # One closed spline through 36 points: a single smooth face (a polygon's many facets made the
    # base and its filling slow and heavy to tessellate).
    pts = []
    for k in range(36):
        t = 2 * math.pi * k / 36
        rad = r * (0.66 + 0.17 * math.cos(6 * (t - math.pi / 2)))
        pts.append((rad * math.cos(t), rad * math.sin(t)))
    return Circle(r) - Face(Wire([Spline(*pts, periodic=True)]))


def _labels(p: BitHolderParams):
    """What is engraved and filled: the plain rows' labels at both ends (the icon before the left
    one), the torx and hex rows' icon and per size its label under its bits."""
    out = []
    for r in layout(p)["rows"]:
        for kind, x, y in r["icons"]:
            out.append(Pos(x, y) * _icon(kind, p.font_size))
        for t, x, y, size, align in r["texts"]:
            out.append(Pos(x, y) * printable_text(t, size, align=align))
    return out


def _rounded(x0: float, x1: float, y0: float, y1: float, r: float):
    return Pos((x0 + x1) / 2, (y0 + y1) / 2) * (RectangleRounded(x1 - x0, y1 - y0, r) if r > 0.01
                                                 else Rectangle(x1 - x0, y1 - y0))


def _along_x(x0: float, x1: float, profile):
    """Extrude a profile drawn in the YZ plane (x: y, y: z) from x0 to x1."""
    return Pos(x0, 0, 0) * extrude(Plane.YZ * profile, amount=x1 - x0)


def build_base(p: BitHolderParams):
    """The base as it stands; and the labels' filling (or None)."""
    hb = base_height(p)
    left, right, front, back = base_extent(p)
    base = extrude(_rounded(left, right, front, back, CORNER), amount=hb)
    holes = handle_layout(p)
    if holes:
        w, _, _ = lid_size(p)
        hb2 = block_height(p)
        block = extrude(_rounded(w / 2 + SIDE_GAP, right, front, back, CORNER), amount=hb2)
        base = base + block
        base = base - [Pos(x, y, hb2 - dep) * extrude(Circle(dia / 2), amount=dep + 1) for _, x, y, dia, dep, _ in holes]
    # The hinge's base knuckles: a cylinder on a block down to the ledge, with the pin's hole.
    ay, az = hinge_axis(p)
    k = knuckle_radius(p)
    knuckle = Pos(ay, az) * Circle(k) + Pos(ay, (hb + az) / 2) * Rectangle(2 * k, az - hb + 0.02)
    for x0, x1, kind in knuckle_spans(p):
        if kind == "base":
            base = base + _along_x(x0, x1, knuckle)
    pin = _along_x(-1000, 1000, Pos(ay, az) * Circle((p.hinge_pin + p.pin_fit) / 2))
    base = base - pin
    # The bit holes and the labels last, in one cut: the many small faces they add would slow
    # every boolean after them. The holes are one tool per depth, copied.
    hole = {e: Pos(0, 0, hb - p.hole_depth - e) * extrude(_bit_hole(p, 0, 0), amount=p.hole_depth + e + 1)
            for e in {e for _, _, e in bit_holes(p)}}
    tools = [Pos(x, y, 0) * hole[e] for x, y, e in bit_holes(p)]
    tools += [Pos(x, y, hb - p.magnet_depth) * extrude(Circle(p.magnet_diameter / 2), amount=p.magnet_depth + 1)
              for x, y in magnet_positions(p)]
    filling = None
    if p.label_depth > 0:
        text = _labels(p)
        tools += [Pos(0, 0, hb - p.label_depth) * extrude(t, amount=p.label_depth + 1) for t in text]
        filling = [Pos(0, 0, hb - p.label_depth) * extrude(t, amount=p.label_depth + p.label_raise) for t in text]
    base = base - tools
    return base, filling


def build_lid(p: BitHolderParams):
    """The lid closed onto the base."""
    zb = lid_bottom(p)
    w, d, h = lid_size(p)
    t = p.lid_wall
    # Its vertical corners rounded like the base's (they meet at the front left).
    lid = Pos(0, 0, zb) * extrude(_rounded(-w / 2, w / 2, -d / 2, d / 2, CORNER), amount=h)
    cavity = _rounded(-w / 2 + t, w / 2 - t, -d / 2 + t, d / 2 - t, max(CORNER - t, 0.5))
    # The magnets' posts: the front corners filled, rounded round the magnet, up to the rim.
    post = p.magnet_diameter / 2 + MAGNET_WALL
    for x, y in magnet_positions(p):
        sx = 1 if x > 0 else -1
        cavity = cavity - (Pos(x, y) * Circle(post) + Pos(x + sx * 10, y + post - 10) * Rectangle(20, 20)
                           + Pos(x + sx * (10 - post), y - 10) * Rectangle(20, 20))
    lid = lid - Pos(0, 0, zb - 1) * extrude(cavity, amount=h + 1 - p.lid_thickness)
    for x, y in magnet_positions(p):
        lid = lid - Pos(x, y, zb - 1) * extrude(Circle(p.magnet_diameter / 2), amount=p.magnet_depth + 1)
    # The lip to lift it by, at the top's front edge (on the bed when printed).
    lw, lo, lt = LIP
    lid = lid + Pos(0, -d / 2 - lo / 2, zb + h - lt) * extrude(Rectangle(lw, lo + 0.02), amount=lt)
    # Knuckles: a cylinder round the axis on a gusset from the back wall, its top at 45 degrees
    # (so it prints upside down without supports), with the pin's hole.
    ay, az = hinge_axis(p)
    k = knuckle_radius(p)
    yb = d / 2
    ty, tz = ay + k / math.sqrt(2), az + k / math.sqrt(2)  # where the gusset's slope touches the knuckle
    gusset = Polygon((yb - 0.01, zb), (ay, zb), (ty, tz), (yb - 0.01, tz + ty - yb), align=None)
    knuckle = Pos(ay, az) * Circle(k) + gusset
    for x0, x1, kind in knuckle_spans(p):
        if kind == "lid":
            lid = lid + _along_x(x0, x1, knuckle)
    lid = lid - _along_x(-1000, 1000, Pos(ay, az) * Circle((p.hinge_pin + p.pin_play) / 2))
    return lid


LID_MARK_DEPTH = 0.6  # mm, the QR code and texts inlaid in the lid's top (printed on the bed: its first layers)
LID_MARK_MARGIN = 4.0  # mm from the lid's edges
LID_TITLE_SIZE = 8.0  # mm, the title's height
LID_NOTE_SIZE = 10.0  # mm, the note's height (inside the lid)
LID_CAPTION_SIZE = 5.0  # mm, the caption's height (below the QR code)
LID_MARK_GAP = 3.0  # mm between the texts and the QR code (the code's own quiet zone: the lid's colour)


def _qr_modules(url: str) -> list[list[bool]]:
    import segno  # only for a lid with a QR code

    q = segno.make(url, error="m", micro=False)
    return [[bool(v) for v in row] for row in q.matrix]


def lid_marks_layout(p: BitHolderParams) -> dict:
    """Where the lid's marks go (centred along X; y of each centre) and the QR code's module size."""
    w, d, _ = lid_size(p)
    heading = p.lid_heading.strip()
    title = p.lid_title.strip()
    caption = p.lid_caption.strip()
    n = len(_qr_modules(p.lid_url)) if p.lid_url.strip() else 0
    texts = (LID_TITLE_SIZE + LID_MARK_GAP if heading else 0) + (LID_TITLE_SIZE + LID_MARK_GAP if title else 0) + (LID_CAPTION_SIZE + LID_MARK_GAP if caption else 0)
    room = d - 2 * LID_MARK_MARGIN - texts
    module = min(2.0, room / n, (w - 2 * LID_MARK_MARGIN) / n) if n else 0.0
    qr = n * module
    total = qr + texts
    y = total / 2  # from the back (+Y) down
    out = {"module": module, "n": n}
    if heading:
        out["heading"] = y - LID_TITLE_SIZE / 2
        y -= LID_TITLE_SIZE + LID_MARK_GAP
    if title:
        out["title"] = y - LID_TITLE_SIZE / 2
        y -= LID_TITLE_SIZE + LID_MARK_GAP
    if n:
        out["qr"] = y - qr / 2
        y -= qr + LID_MARK_GAP
    if caption:
        out["caption"] = y - LID_CAPTION_SIZE / 2
    return out


def build_lid_marks(p: BitHolderParams):
    """The QR code, the title above it and the caption below it inlaid in the lid's top, and the note inlaid in the underside of
    the top (inside, readable when the lid is open: its letters' tops towards the lid's front,
    which is up then), the lid closed: (black, red, blue) lists of solids; blue: the heading above the title."""
    lay = lid_marks_layout(p)
    _, _, h = lid_size(p)
    top = lid_bottom(p) + h
    z0 = top - LID_MARK_DEPTH
    black, red, blue = [], [], []
    if lay["n"]:
        rows = _qr_modules(p.lid_url)
        m, n = lay["module"], lay["n"]
        x0, y0 = -n * m / 2, lay["qr"] + n * m / 2
        for i, row in enumerate(rows):  # each run of dark modules in a row as one bar
            j = 0
            while j < n:
                if row[j]:
                    k = j
                    while k < n and row[k]:
                        k += 1
                    black.append(Pos(x0 + (j + k) * m / 2, y0 - (i + 0.5) * m, z0) * Box((k - j) * m + 0.001, m + 0.001, LID_MARK_DEPTH,
                                                                                         align=(Align.CENTER, Align.CENTER, Align.MIN)))
                    j = k
                else:
                    j += 1
    black_solids = []
    if black:  # the QR code's bars, fused in one go (one by one is slow)
        black_solids.append(Part(black[0].fuse(*black[1:]).clean().wrapped) if len(black) > 1 else black[0])
    if p.lid_note.strip():
        ceiling = top - p.lid_thickness
        note = extrude(printable_text(p.lid_note.strip(), LID_NOTE_SIZE, align=(Align.CENTER, Align.CENTER)), amount=LID_MARK_DEPTH)
        # Turned over about X: read from below, its top towards -Y (the front, up when open).
        black_solids.append(Pos(0, 0, ceiling) * Rot(180, 0, 0) * Pos(0, 0, -LID_MARK_DEPTH) * note)
    if "caption" in lay:
        black_solids.append(Pos(0, 0, z0) * extrude(Pos(0, lay["caption"]) * printable_text(
            p.lid_caption.strip(), LID_CAPTION_SIZE, align=(Align.CENTER, Align.CENTER)), amount=LID_MARK_DEPTH))
    if "heading" in lay:
        blue.append(Pos(0, 0, z0) * extrude(Pos(0, lay["heading"]) * printable_text(
            p.lid_heading.strip(), LID_TITLE_SIZE, align=(Align.CENTER, Align.CENTER)), amount=LID_MARK_DEPTH))
    if "title" in lay:
        red.append(Pos(0, 0, z0) * extrude(Pos(0, lay["title"]) * printable_text(p.lid_title.strip(), LID_TITLE_SIZE,
                                                                                    align=(Align.CENTER, Align.CENTER)),
                                          amount=LID_MARK_DEPTH))
    return black_solids, red, blue


def build_bits(p: BitHolderParams):
    """Plain hexagonal bits in every hole, for the page's assembled view (not in the files)."""
    return [Pos(0, 0, base_height(p) - p.hole_depth - e) * extrude(_hex(p, x, y, 6.35), amount=p.bit_length + e)
            for x, y, e in bit_holes(p)]


def build_bit_holder(p: BitHolderParams, assembled: bool = False) -> Compound:
    """Base and lid in print orientation side by side (the lid upside down, its top on the bed,
    in front of the base), or assembled: the lid closed, bits in the holes."""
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
    black, red, blue = build_lid_marks(p)
    marks = [(black, "lid_marks", LID_MARK_COLOUR), (red, "lid_title", LID_TITLE_COLOUR), (blue, "lid_heading", LID_HEADING_COLOUR)]
    if black or red or blue:
        lid = lid - black - red - blue
    if assembled:
        bits = Part(Compound([s for b in build_bits(p) for s in b.solids()]).wrapped)
        bits.label, bits.color = "bits", BIT_COLOUR
        children.append(bits)
    else:
        # Turned over about X: the top on the bed, the knuckles at the far side (away from the base).
        _, d, h = lid_size(p)
        top = lid_bottom(p) + h
        front = base_extent(p)[2]
        flip = Pos(0, front - 10 - (d / 2 + LIP[1]), 0) * Rot(180, 0, 0) * Pos(0, 0, -top)  # top on the bed, 10 mm in front of the base
        lid = flip * lid
        marks = [([flip * s for s in solids], label, colour) for solids, label, colour in marks]
    for solids, label, colour in marks:
        if solids:
            body = Part(Compound([s for b in solids for s in b.solids()]).wrapped)
            body.label, body.color = label, colour
            children.append(body)
    lid = Part(lid.wrapped)
    lid.label, lid.color = "lid", LID_COLOUR
    children.insert(1, lid)
    return Compound(children=children, label="bit_holder")


def build_bit_holder_assembled(p: BitHolderParams) -> Compound:
    """For the page's assembled view."""
    return build_bit_holder(p, assembled=True)


def describe(p: BitHolderParams) -> str:
    names = label_list(p)
    w, d, h = lid_size(p)
    left, right, front, back = base_extent(p)
    holes = handle_layout(p)
    n = {k: sum(1 for hh in holes if hh[0] == k) for k in ("small", "large", "bought")}
    parts = []
    if n["large"]:
        parts.append(f"{n['large']} printed {p.large_diameter:g} mm handle{'s' if n['large'] != 1 else ''}")
    if n["small"]:
        parts.append(f"{n['small']} printed {p.small_diameter:g} mm handle{'s' if n['small'] != 1 else ''}")
    if n["bought"]:
        parts.append(f"{n['bought']} bought screwdriver{'s' if n['bought'] != 1 else ''} (upright, "
                     f"{p.bought_socket:g} mm sockets for the handle, {p.bought_depth:g} mm deep)")
    ncols = len({round(hh[1], 3) for hh in holes})
    handles = (f" Beside them, level with the bits' base ({base_height(p):g} mm high), a block for " + ", ".join(parts)
               + f", in {ncols} column{'s' if ncols != 1 else ''} (from the back: bought, large, small)." if parts else "")
    rows = []
    if names:
        rows.append(f"{len(names)} size{'s' if len(names) != 1 else ''} x {p.bits} bits, a row per size (labelled at both ends)")
    for kind, sizes in pair_rows(p):
        rows.append(f"{len(sizes)} {kind} size{'s' if len(sizes) != 1 else ''} x {p.pair_bits} in a row in front "
                    f"(smallest left, each size's label under its bits)")
    present = label_list(p) + [s for _, sizes in pair_rows(p) for s in sizes]
    deeper = [s for s in present if extra_depth(p, s) > 0]
    long = (f" ({', '.join(deeper)}: {p.hole_depth + p.long_extra:g} mm deep, for bits of {p.bit_length + p.long_extra:g} mm)"
            if deeper else "")
    magnets = (f" Two pairs of magnets in the front corners keep the lid closed: glue them in holes {p.magnet_diameter:g} mm across and "
               f"{p.magnet_depth:g} mm deep (check that each pair attracts)." if p.magnet_diameter else "")
    return (f"{len(bit_positions(p))} bits: " + "; ".join(rows) + f". In hexagonal holes "
            f"{p.hole_size:g} mm across flats and {p.hole_depth:g} mm deep{long}, under a lid {w:.0f} x {d:.0f} x {h:.0f} mm "
            f"hinged at the back; it opens upwards and rests open at about {open_angle(p):.0f} degrees.{magnets}{handles} "
            f"The base is {right - left:.0f} x {back - front:.0f} mm. Hinge pin: a {p.hinge_pin:g} mm rod "
            f"(e.g. steel, or filament) {w - 2 * HINGE_INSET:.0f} mm long. Print the base as it stands and the lid upside down, "
            f"without supports.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Bit holder with a hinged lid (STEP)")
    d = BitHolderParams()
    for name, value in vars(d).items():
        if isinstance(value, bool):
            ap.add_argument(f"--{name.replace('_', '-')}", action=argparse.BooleanOptionalAction, default=value)
        else:
            ap.add_argument(f"--{name.replace('_', '-')}", type=type(value), default=value)
    ap.add_argument("--assembled", action="store_true", help="the lid closed, bits in the holes")
    ap.add_argument("--out", default="bit_holder.step")
    a = ap.parse_args()
    p = BitHolderParams(**{name: getattr(a, name) for name in vars(d)})
    export_step(build_bit_holder(p, a.assembled), a.out)
    print(describe(p))
    print(f"Wrote {a.out}")


if __name__ == "__main__":
    main()
