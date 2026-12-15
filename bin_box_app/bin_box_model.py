"""
    Bin box: an open box (no lid), width x depth x height outside, divided into columns x rows
    bins by inner walls, with a thumb cut: a U-shaped notch in the top of the front wall, to
    get a grip on the box or what's in it.

    One solid, printed as it stands (open side up), no supports:
      - the outer wall `wall` thick, its vertical corners rounded (corner_radius outside);
      - a floor `floor` thick;
      - inner walls `inner_wall` thick between the bins; columns along X (the width), rows along
        Y (the depth), all bins the same size;
      - optionally a thumb cut, centred in the front wall (-Y), `thumb_width` wide and
        `thumb_depth` deep from the top, with a round bottom. Inner walls it reaches (with an
        even number of columns, the middle one) are cut down to the notch's height for half the
        notch's width behind the front wall and rise back to the top at 45 degrees (a chamfer).

    The inner walls can end below the box's top (inner_wall_drop), so things in the bins are
    easier to get hold of. With side_ribs they do so in the middle only: where an inner wall meets
    the outer wall it keeps the box's full height and slopes down over side_ribs mm, a diagonal
    rib that keeps the outer wall from being squeezed in.

    Optionally with a lid (lid): a cap that slips over the box's top, its top `floor` thick and
    its skirt `wall` thick, `lid_height` high outside, `lid_clearance` wider than the box all
    round; printed beside the box, top down. The closed box is `floor` higher than the box.
    Optionally with cartoon artwork inlaid in the lid's top in a few colours (lid_art, see
    lid_art.py); the lid is then white.

    Can also be run standalone:  python bin_box_app/bin_box_model.py --columns 4 --rows 3 --out bins.step
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass

from bin_box_app.lid_art import ART_DEPTH, ART_FRAME, ART_MARGIN, ARTS, COLOURS, LID_COLOUR, MIN_SCALE, art_scale, lid_art
from build123d import Compound, Part, Plane, Polygon, Pos, RectangleRounded, Rectangle, export_step, extrude

BIN_CORNER = 1.0  # mm, the bins' inside corner radius (at least; more where the box's corner is rounder)


@dataclass
class BinBoxParams:
    width: float = 120.0  # mm, outside along X
    depth: float = 80.0  # mm, outside along Y
    height: float = 40.0  # mm, outside, floor included
    wall: float = 1.6  # mm, outer wall
    floor: float = 1.2  # mm
    inner_wall: float = 1.2  # mm, between the bins
    columns: int = 3  # bins along X
    rows: int = 2  # bins along Y
    corner_radius: float = 3.0  # mm, outside vertical corners
    thumb_cut: bool = True  # one, centred in the front wall
    thumb_width: float = 20.0  # mm
    thumb_depth: float = 15.0  # mm, from the top
    lid: bool = False  # a cap that slips over the top, printed beside the box
    lid_height: float = 12.0  # mm, the lid outside, its top included
    lid_clearance: float = 0.2  # mm, between the box and the lid's skirt, all round
    inner_wall_drop: float = 0.0  # mm, the inner walls' top below the box's top (0: as high as the box)
    side_ribs: float = 0.0  # mm, how far the diagonal ribs reach in from the outer wall where the inner walls are lowered (0: none)
    lid_art: str = ""  # cartoon artwork inlaid in the lid's top (lid_art.ARTS), "" for none


# Presets for the page: picking one fills in all settings. The first is the default box.
PRESETS = {
    "Bins, 3 x 2 (120 x 80 x 40 mm)": BinBoxParams(),
    "Small parts tray, 5 x 3 (150 x 100 x 25 mm)": BinBoxParams(width=150.0, depth=100.0, height=25.0, columns=5, rows=3,
                                                                 thumb_cut=False),
    "Single box with lid (80 x 80 x 50 mm)": BinBoxParams(width=80.0, depth=80.0, height=50.0, columns=1, rows=1,
                                                           thumb_cut=False, lid=True),
    # 44 mm bins for pieces 42.6 mm square (a 40 mm cube, a connector and a tile with its holder), 92.8 mm deep.
    "Game pieces: 8 on 40 mm cubes, with lid": BinBoxParams(width=182.8, depth=92.4, height=94.0, columns=4, rows=2,
                                                             thumb_cut=False, lid=True, inner_wall_drop=40.0,
                                                             side_ribs=20.0,
                                                             lid_art="euv"),
    # 41 mm bins, 40.8 mm deep.
    "AprilTag cubes: 8 of 40 mm, with lid": BinBoxParams(width=170.8, depth=86.4, height=42.0, columns=4, rows=2,
                                                          thumb_cut=False, lid=True, inner_wall_drop=15.0),
}

LID_GAP = 10.0  # mm between the box and its lid as laid out for printing


def bin_size(p: BinBoxParams) -> tuple[float, float]:
    """A bin's inside width (X) and depth (Y)."""
    return ((p.width - 2 * p.wall - (p.columns - 1) * p.inner_wall) / p.columns,
            (p.depth - 2 * p.wall - (p.rows - 1) * p.inner_wall) / p.rows)


def _bin_corner(p: BinBoxParams) -> float:
    bw, bd = bin_size(p)
    return min(max(BIN_CORNER, p.corner_radius - p.wall), bw / 2 - 0.01, bd / 2 - 0.01)


def validate(p: BinBoxParams) -> None:
    for name in ("width", "depth", "height", "wall", "floor", "inner_wall"):
        if not getattr(p, name) > 0:
            raise ValueError(f"{name.replace('_', ' ').capitalize()} must be greater than 0.")
    if max(p.width, p.depth, p.height) > 1000:
        raise ValueError("The box can be at most 1000 mm in any direction.")
    if not (1 <= p.columns <= 50 and 1 <= p.rows <= 50):
        raise ValueError("Columns and rows must be between 1 and 50.")
    if p.height <= p.floor + 1:
        raise ValueError("The height must be at least 1 mm more than the floor.")
    bw, bd = bin_size(p)
    if bw < 2 or bd < 2:
        raise ValueError(f"The bins would be {bw:.1f} x {bd:.1f} mm inside: make the box larger, the walls thinner or "
                         "use fewer columns or rows (at least 2 mm).")
    if not 0 <= p.corner_radius <= min(p.width, p.depth) / 2 - 0.01:
        raise ValueError("The corner radius must be at least 0 and less than half the box's width and depth.")
    if not 0 <= p.inner_wall_drop <= p.height - p.floor:
        raise ValueError(f"The inner walls can be lowered by 0 to {p.height - p.floor:g} mm (down to the floor).")
    if p.side_ribs < 0:
        raise ValueError("The side ribs must be at least 0 mm.")
    if p.inner_wall_drop > 0 and p.side_ribs > 0:
        spans = ([p.depth - 2 * p.wall] if p.columns > 1 else []) + ([p.width - 2 * p.wall] if p.rows > 1 else [])
        if spans and p.side_ribs > min(spans) / 2:
            raise ValueError(f"The side ribs can reach in at most {min(spans) / 2:g} mm (there they meet in the middle).")
    if p.lid:
        if not p.floor + 1 <= p.lid_height <= p.height + p.floor:
            raise ValueError(f"The lid must be between {p.floor + 1:g} mm (1 mm of skirt) and {p.height + p.floor:g} mm high "
                             "(down to the box's bottom).")
        if not 0 <= p.lid_clearance <= 5:
            raise ValueError("The lid's clearance must be between 0 and 5 mm.")
    if p.lid_art:
        if p.lid_art not in ARTS:
            raise ValueError(f"Unknown lid artwork {p.lid_art!r}: one of {', '.join(a for a in ARTS if a)}.")
        if not p.lid:
            raise ValueError("Artwork needs a lid.")
        if p.floor < ART_DEPTH + 0.4:
            raise ValueError(f"Artwork on the lid needs a floor (the lid's top) of at least {ART_DEPTH + 0.4:g} mm "
                             f"(it is inlaid {ART_DEPTH:g} mm deep).")
        w, d = lid_size(p)
        if art_scale(w, d) < MIN_SCALE:
            small = (ART_FRAME[0] * MIN_SCALE + 2 * ART_MARGIN, ART_FRAME[1] * MIN_SCALE + 2 * ART_MARGIN)
            raise ValueError(f"The lid is too small for the artwork: at least {small[0]:g} x {small[1]:g} mm "
                             f"(it is {w:g} x {d:g} mm).")
    if p.thumb_cut:
        most = p.width - 2 * max(p.corner_radius, p.wall) - 2
        if not 0 < p.thumb_width <= most:
            raise ValueError(f"The thumb cut must be more than 0 and at most {most:g} mm wide (the front wall's straight part).")
        if not 0 < p.thumb_depth <= p.height - p.floor:
            raise ValueError(f"The thumb cut must be more than 0 and at most {p.height - p.floor:g} mm deep "
                             "(down to the floor).")


def build_bin_box(p: BinBoxParams) -> Compound:
    """The box, standing on the XY plane, centred on the origin."""
    validate(p)
    box = extrude(_rounded(p.width, p.depth, p.corner_radius), amount=p.height)
    bw, bd = bin_size(p)
    r = _bin_corner(p)
    x0, y0 = -p.width / 2 + p.wall + bw / 2, -p.depth / 2 + p.wall + bd / 2
    xs = [x0 + i * (bw + p.inner_wall) for i in range(p.columns)]
    ys = [y0 + j * (bd + p.inner_wall) for j in range(p.rows)]
    pockets = [Pos(x, y, p.floor) * extrude(_rounded(bw, bd, r), amount=p.height) for x in xs for y in ys]
    box = box - pockets
    if p.inner_wall_drop > 0:  # the inner walls end lower: the inside is open above them, wall to wall
        inside = _rounded(p.width - 2 * p.wall, p.depth - 2 * p.wall, r)
        opening = Pos(0, 0, p.height - p.inner_wall_drop) * extrude(inside, amount=p.inner_wall_drop + 1)
        ribs = _side_ribs(p, xs, ys)
        box = box - (opening - ribs if ribs else opening)
    if p.thumb_cut:
        # Through the front wall, and back as far as the bins' rounded corners reach, so no
        # corner fill (where an inner wall meets the front wall) is left standing in it.
        inside = -p.depth / 2 + p.wall
        front, back = -p.depth / 2 - 1.0, inside + r + 0.01
        w, d = p.thumb_width, p.thumb_depth
        rr = min(w / 2, d) - 0.01  # the U's bottom radius
        notch = _rounded(w, 2 * d, rr)
        box = box - Pos(0, back, p.height) * extrude(Plane.XZ * notch, amount=back - front)
        # Inner walls the notch reaches: cut down to the notch's height there for half the
        # notch's width behind the front wall, then rising to the top at 45 degrees (a
        # chamfer), in the front row only; their corner fills with them.
        half = p.inner_wall / 2 + r
        for x in xs[:-1]:
            xr = x + bw / 2 + p.inner_wall / 2  # the inner wall right of this column
            reach = abs(xr) - half  # its nearest side
            if reach >= w / 2:
                continue
            off = max(0.0, reach - (w / 2 - rr))  # into the U's rounded part
            bottom = p.height - d + (rr - math.sqrt(max(rr * rr - off * off, 0.0)) if off > 0 else 0.0)
            flat = inside + w / 2
            end = min(flat + (p.height - bottom), inside + bd)  # the ramp's top; cut short (then straight up) at the front row's end
            ramp = [(front, p.height + 1), (front, bottom), (flat, bottom), (end, bottom + (end - flat)), (end, p.height + 1)]
            profile = Plane.YZ * Polygon(*ramp, align=None)
            box = box - Pos(xr - half - 0.01, 0, 0) * extrude(profile, amount=2 * half + 0.02)
    part = Part(box.wrapped)
    part.label = "bin_box"
    children = [part]
    if p.lid:
        w, d = lid_size(p)  # beside the box's long side, so both fit a print bed sooner
        at = (0, p.depth / 2 + LID_GAP + d / 2, 0) if p.depth <= p.width else (p.width / 2 + LID_GAP + w / 2, 0, 0)
        cap = _lid(p)
        art = lid_art(p.lid_art, w, d)
        if art:
            cap = cap - list(art.values())
        lid = Part((Pos(*at) * cap).wrapped)
        lid.label = "lid"
        if art:
            lid.color = LID_COLOUR
        children.append(lid)
        for colour, solid in art.items():
            body = Part((Pos(*at) * solid).wrapped)
            body.label, body.color = f"lid_art_{colour}", COLOURS[colour]
            children.append(body)
    return Compound(children=children, label="bin_box")


def _side_ribs(p: BinBoxParams, xs: list[float], ys: list[float]) -> list:
    """What stays of the lowered inner walls at the outer walls: triangles, full height at the outer
    wall, down to the lowered height side_ribs further in. As wide as the inner wall with the bins'
    corner fills on both sides, so the ribs keep their fillets against the outer wall."""
    if p.side_ribs <= 0:
        return []
    bw, bd = bin_size(p)
    half = p.inner_wall / 2 + _bin_corner(p)
    low = p.height - p.inner_wall_drop

    def pair(span: float, plane: Plane):  # the ribs at both ends of an inner wall `span` long
        e, top = span / 2, p.height + 2  # upright above the box's top, where there is nothing to keep
        for s in (-1, 1):
            points = [(s * (e + 1), low - 1), (s * (e - p.side_ribs), low - 1), (s * (e - p.side_ribs), low),
                      (s * e, p.height), (s * e, top), (s * (e + 1), top)]
            yield extrude(plane * Polygon(*points, align=None), amount=half, both=True)

    ribs = [Pos(x + (bw + p.inner_wall) / 2, 0, 0) * rib for x in xs[:-1] for rib in pair(p.depth - 2 * p.wall, Plane.YZ)]
    ribs += [Pos(0, y + (bd + p.inner_wall) / 2, 0) * rib for y in ys[:-1] for rib in pair(p.width - 2 * p.wall, Plane.XZ)]
    return ribs


def lid_size(p: BinBoxParams) -> tuple[float, float]:
    """The lid's outside width (X) and depth (Y)."""
    grow = 2 * (p.lid_clearance + p.wall)
    return p.width + grow, p.depth + grow


def _lid(p: BinBoxParams):
    """The lid as printed: top down on the XY plane, centred on the origin."""
    w, d = lid_size(p)
    c = p.lid_clearance
    r_in = p.corner_radius + c if p.corner_radius > 0.01 else 0.0
    cap = extrude(_rounded(w, d, r_in + p.wall if r_in > 0 else 0.0), amount=p.lid_height)
    return cap - Pos(0, 0, p.floor) * extrude(_rounded(p.width + 2 * c, p.depth + 2 * c, r_in), amount=p.lid_height)


def lid_art_colours(p: BinBoxParams) -> list[str]:
    return ["black", "purple", "red", "blue"] if p.lid_art == "euv" else []


def _rounded(w: float, h: float, r: float):
    return RectangleRounded(w, h, r) if r > 0.01 else Rectangle(w, h)


def describe(p: BinBoxParams) -> str:
    bw, bd = bin_size(p)
    n = p.columns * p.rows
    bins = f"{n} bin{'s' if n != 1 else ''} ({p.columns} x {p.rows}), each {bw:.1f} x {bd:.1f} x {p.height - p.floor:g} mm inside"
    thumbs = (f"a thumb cut ({p.thumb_width:g} x {p.thumb_depth:g} mm) in the middle of the front wall" if p.thumb_cut
              else "no thumb cut")
    lower = f" ending {p.inner_wall_drop:g} mm below the top" if p.inner_wall_drop > 0 else ""
    if p.inner_wall_drop > 0 and p.side_ribs > 0 and n > 1:
        lower += f" in the middle, with diagonal ribs up to the top at the outer walls (reaching in {p.side_ribs:g} mm)"
    lid = ""
    if p.lid:
        w, d = lid_size(p)
        lid = (f" A lid that slips over the top, {w:g} x {d:g} x {p.lid_height:g} mm outside ({p.lid_clearance:g} mm clearance), "
               f"printed top down beside the box; closed, the box is {p.height + p.floor:g} mm high.")
        if p.lid_art:
            lid += (f" Artwork ({ARTS[p.lid_art]}) inlaid {ART_DEPTH:g} mm deep in the lid's top, in "
                    f"{len(lid_art_colours(p))} colours besides the lid's white: "
                    f"{', '.join(lid_art_colours(p))}.")
    return (f"Box {p.width:g} x {p.depth:g} x {p.height:g} mm outside, {p.wall:g} mm walls, {p.floor:g} mm floor; "
            f"{bins}, {p.inner_wall:g} mm inner walls{lower}; {thumbs}. Print it as it stands, no supports.{lid}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Bin box (STEP)")
    d = BinBoxParams()
    for name, value in vars(d).items():
        if isinstance(value, bool):
            ap.add_argument(f"--{name.replace('_', '-')}", action=argparse.BooleanOptionalAction, default=value)
        else:
            ap.add_argument(f"--{name.replace('_', '-')}", type=type(value), default=value)
    ap.add_argument("--out", default="bin_box.step")
    a = ap.parse_args()
    p = BinBoxParams(**{name: getattr(a, name) for name in vars(d)})
    export_step(build_bin_box(p), a.out)
    print(describe(p))
    print(f"Wrote {a.out}")


if __name__ == "__main__":
    main()
