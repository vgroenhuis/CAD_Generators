"""
    Bin box: an open box (no lid), width x depth x height outside, divided into columns x rows
    bins by inner walls, with thumb cuts: U-shaped notches in the top of the walls to reach in
    and grab what lies in a bin (cards, small parts).

    One solid, printed as it stands (open side up), no supports:
      - the outer wall `wall` thick, its vertical corners rounded (corner_radius outside);
      - a floor `floor` thick;
      - inner walls `inner_wall` thick between the bins; columns along X (the width), rows along
        Y (the depth), all bins the same size;
      - thumb cuts, one per column, centred on it, `thumb_width` wide and `thumb_depth` deep
        from the top, with a round bottom: in the front wall (-Y) only ("front"), in the front
        wall and every inner wall along X ("all": every bin gets one in its front wall), or none.
        The back wall never gets one.

    Can also be run standalone:  python bin_box_app/bin_box_model.py --columns 4 --rows 3 --out bins.step
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass

from build123d import Compound, Part, Plane, Pos, RectangleRounded, Rectangle, export_step, extrude

THUMB_MODES = ("all", "front", "none")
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
    thumb_cut: str = "all"  # "all", "front" or "none"
    thumb_width: float = 20.0  # mm
    thumb_depth: float = 15.0  # mm, from the top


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
    if p.thumb_cut not in THUMB_MODES:
        raise ValueError(f"Thumb cut must be one of: {', '.join(THUMB_MODES)}.")
    if p.thumb_cut != "none":
        if not 0 < p.thumb_width <= bw:
            raise ValueError(f"The thumb cut must be more than 0 and at most a bin's width ({bw:.1f} mm) wide.")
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
    if p.thumb_cut != "none":
        # Through the front wall, and with "all" through the inner walls along X up to the last
        # one (the back row's front wall), never the back wall.
        front = -p.depth / 2 - 1.0
        back = -p.depth / 2 + p.wall + 0.5 if p.thumb_cut == "front" or p.rows == 1 else ys[-1] - bd / 2 + 0.01
        w, d = p.thumb_width, p.thumb_depth
        notch = _rounded(w, 2 * d, min(w / 2, d) - 0.01)  # its bottom half: the U
        cuts = [Pos(x, back, p.height) * extrude(Plane.XZ * notch, amount=back - front) for x in xs]
        box = box - cuts
    part = Part(box.wrapped)
    part.label = "bin_box"
    return Compound(children=[part], label="bin_box")


def _rounded(w: float, h: float, r: float):
    return RectangleRounded(w, h, r) if r > 0.01 else Rectangle(w, h)


def describe(p: BinBoxParams) -> str:
    bw, bd = bin_size(p)
    n = p.columns * p.rows
    bins = f"{n} bin{'s' if n != 1 else ''} ({p.columns} x {p.rows}), each {bw:.1f} x {bd:.1f} x {p.height - p.floor:g} mm inside"
    thumbs = {"all": f"a thumb cut ({p.thumb_width:g} x {p.thumb_depth:g} mm) in the front wall of every bin",
              "front": f"thumb cuts ({p.thumb_width:g} x {p.thumb_depth:g} mm) in the front wall",
              "none": "no thumb cuts"}[p.thumb_cut]
    return (f"Box {p.width:g} x {p.depth:g} x {p.height:g} mm outside, {p.wall:g} mm walls, {p.floor:g} mm floor; "
            f"{bins}, {p.inner_wall:g} mm inner walls; {thumbs}. Print it as it stands, no supports.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Bin box (STEP)")
    d = BinBoxParams()
    for name, value in vars(d).items():
        ap.add_argument(f"--{name.replace('_', '-')}", type=type(value), default=value)
    ap.add_argument("--out", default="bin_box.step")
    a = ap.parse_args()
    p = BinBoxParams(**{name: getattr(a, name) for name in vars(d)})
    export_step(build_bin_box(p), a.out)
    print(describe(p))
    print(f"Wrote {a.out}")


if __name__ == "__main__":
    main()
