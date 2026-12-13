"""
    Screwdriver handle for heavier work around a bought magnetic bit holder (a steel tube of
    10 x 35 mm with a 1/4" hex shank of 25 mm, 60 mm in all, a bit held in the tube's front end).

    The holder's shank and most of its tube go into the handle; the tube sticks out the last
    10 mm, so the bit can be changed as in a drill. No magnet, no storage holes and no cap: the
    handle is solid (printed with 100% infill) apart from the socket, a two-step hole from the top:
      * a round bore for the tube (`bore_diameter`, `bore_depth` deep), whose flat floor the
        tube's end rests on, with a small lead-in chamfer at its mouth
      * below it a hex socket for the shank (`hex_size` across flats, `hex_depth` deep, a little
        longer than the shank so the tube, not the shank's end, takes the push), optionally
        (`hex_reliefs`, off by default for a tight fit) with a round relief (`hex_relief` across)
        at each corner, as printed corners come out rounded
    Both are tight fits by default: with 100% infill a printed hole comes out about its nominal
    size, so 6.60 mm across flats grips a 6.35 mm (1/4") shank.

    The outside is the Screwdriver Handle's: a diamond knurl between smooth collars, a rounded top
    edge (or a taper to a narrower tip), and a flat bottom whose edge is chamfered at 45 degrees
    (`bottom_chamfer`), so it isn't sharp in the hand. Printed upright, socket up: no supports (the socket's floors face up).

    Can also be run standalone:  python bit_holder_handle_model.py --out handle.step
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass

from build123d import (
    Axis, Circle, Color, Compound, Part, Plane, Polygon, Pos, RegularPolygon, Rot, export_step, extrude, revolve,
)

from screwdriver_handle_app.screwdriver_handle_model import (
    BIT_COLOUR, COLLAR_TOP, MIN_WALL, SOCKET_CHAMFER, TAPER_COLLAR, TIP_ROUND, TOP_ROUND, _hex, _outer_rings,
    screw_bit,
)

COLOUR = Color(0.85, 0.35, 0.2)
COLLAR_BOTTOM = 4.0  # mm of smooth grip at the bottom
# The bought holder (as measured): a round steel tube with a 1/4" hex shank.
HOLDER_LENGTH = 60.0
HOLDER_TUBE = 35.0
HOLDER_TUBE_DIAMETER = 10.0
HOLDER_SHANK = HOLDER_LENGTH - HOLDER_TUBE  # 25 mm
SHANK_SIZE = 6.35  # across flats
HOLDER_COLOUR = Color(0.78, 0.79, 0.82)


@dataclass
class HolderHandleParams:
    diameter: float = 22.0
    length: float = 120.0
    taper_length: float = 0.0  # the top narrows over this length (0: no taper)
    tip_diameter: float = 16.0  # where the cone would meet the top face (its edge is rounded)
    knurl: bool = True
    knurl_depth: float = 0.7
    knurl_count: int = 24  # diamonds around
    bore_diameter: float = 10.25  # for the 10 mm tube
    bore_depth: float = 25.0  # the 35 mm tube goes in 25 mm, 10 mm stick out
    hex_size: float = 6.60  # across flats, for the 6.35 mm (1/4") shank
    hex_depth: float = 26.0  # the 25 mm shank, and 1 mm to spare at its end
    hex_reliefs: bool = False  # round reliefs at the hex socket's corners (off: the tightest fit)
    hex_relief: float = 0.4  # their diameter
    bottom_chamfer: float = 1.0  # 45 degrees, on the bottom edge (0: a sharp edge)


@dataclass
class Layout:
    """Heights along the axis (mm, from the bottom)."""
    hex_bottom: float
    bore_bottom: float
    length: float
    knurl_bottom: float
    knurl_top: float


def layout(p: HolderHandleParams) -> Layout:
    bore_bottom = p.length - p.bore_depth
    return Layout(bore_bottom - p.hex_depth, bore_bottom, p.length, COLLAR_BOTTOM,
                  p.length - (p.taper_length + TAPER_COLLAR if p.taper_length > 0 else COLLAR_TOP))


def hex_radius(p: HolderHandleParams) -> float:
    """To the hex socket's corners, or the outside of their reliefs."""
    return p.hex_size / math.sqrt(3) + (p.hex_relief / 2 if p.hex_reliefs else 0.0)


def radius_at(p: HolderHandleParams, z: float) -> float:
    """The handle's outer radius at height z (without the knurl and the rounded top edge)."""
    r = p.diameter / 2
    if p.taper_length <= 0 or z <= p.length - p.taper_length:
        return r
    rt = p.tip_diameter / 2
    return r + (rt - r) * min(1.0, (z - (p.length - p.taper_length)) / p.taper_length)


def validate(p: HolderHandleParams) -> None:
    if not 14 <= p.diameter <= 60:
        raise ValueError("The diameter must be between 14 and 60 mm.")
    if not 30 <= p.length <= 400:
        raise ValueError("The length must be between 30 and 400 mm.")
    if not 0 <= p.knurl_depth <= 2:
        raise ValueError("The knurl depth must be between 0 and 2 mm.")
    if not 8 <= p.knurl_count <= 80:
        raise ValueError("The number of diamonds around must be between 8 and 80.")
    if not 2 <= p.hex_size <= 20 or not 2 <= p.hex_depth <= 100:
        raise ValueError("The hex socket must be 2 to 20 mm across flats and 2 to 100 mm deep.")
    if p.hex_reliefs and not 0 < p.hex_relief <= 2:
        raise ValueError("The hex socket's corner reliefs must be more than 0 and at most 2 mm across.")
    if not 0 <= p.bore_depth <= 100:
        raise ValueError("The round bore must be 0 (none) to 100 mm deep.")
    if p.bore_depth > 0 and not 2 * hex_radius(p) + 0.4 <= p.bore_diameter <= 40:
        raise ValueError(f"The round bore must be wider than the hex socket's corners: between "
                         f"{2 * hex_radius(p) + 0.4:.2f} and 40 mm.")
    if not 0 <= p.bottom_chamfer <= COLLAR_BOTTOM - 0.5:
        raise ValueError(f"The bottom chamfer must be between 0 and {COLLAR_BOTTOM - 0.5:g} mm.")
    r = p.diameter / 2
    grip = r - (p.knurl_depth if p.knurl else 0)  # the knurl's grooves
    widest = max(hex_radius(p), p.bore_diameter / 2 if p.bore_depth > 0 else 0)
    if widest > grip - MIN_WALL:
        raise ValueError(f"The socket is too wide for the handle: use a diameter of at least "
                         f"{math.ceil(2 * (widest + MIN_WALL + r - grip))} mm.")
    lay = layout(p)
    if lay.hex_bottom < 3:
        raise ValueError(f"The handle is too short for the socket: make it at least "
                         f"{math.ceil(p.bore_depth + p.hex_depth + 3)} mm long.")
    if p.taper_length > 0:
        if not 2 * TIP_ROUND + 2 <= p.tip_diameter <= p.diameter:
            raise ValueError(f"The tip's diameter must be between {2 * TIP_ROUND + 2:g} mm and the handle's diameter.")
        if not 3 <= p.taper_length <= lay.length - lay.knurl_bottom - TAPER_COLLAR - 5:
            raise ValueError(f"The taper must be 3 to {lay.length - lay.knurl_bottom - TAPER_COLLAR - 5:g} mm long, "
                             "or 0 for none.")
        # The narrowest wall: at the top (around the bore's lead-in) and at the bore's floor (the hex).
        mouth = (p.bore_diameter / 2 if p.bore_depth > 0 else p.hex_size / 2) + SOCKET_CHAMFER + 0.1
        if p.tip_diameter / 2 < max(mouth, widest) + MIN_WALL:
            raise ValueError(f"The tip is too narrow for the socket: use a tip diameter of at least "
                             f"{math.ceil(2 * (max(mouth, widest) + MIN_WALL))} mm.")
    elif p.taper_length < 0:
        raise ValueError("The taper's length must be 0 or more.")
    if p.knurl and lay.knurl_top - lay.knurl_bottom < 5:
        raise ValueError("The handle is too short for a knurl: turn it off or make the handle longer.")


def build_handle(p: HolderHandleParams) -> Part:
    validate(p)
    lay = layout(p)
    # The outside as one polyhedron from the bed up, its bottom edge chamfered (45 degrees: no
    # supports, and not sharp in the hand).
    body = _outer_rings(p, 0.0, lay.length, (lay.knurl_bottom, lay.knurl_top), TOP_ROUND,
                        bottom_chamfer=p.bottom_chamfer)
    tools = [_hex(p.hex_size, lay.hex_bottom, lay.bore_bottom + 0.01)]
    # Optional round reliefs centred on the hex socket's corners: a printed hexagon's corners
    # come out rounded, and the shank's are sharp (without them the fit is tighter).
    corner = p.hex_size / math.sqrt(3)
    for k in range(6 if p.hex_reliefs else 0):
        a = math.radians(60 * k)
        tools.append(Part((Pos(corner * math.cos(a), corner * math.sin(a), lay.hex_bottom) * extrude(
            Circle(p.hex_relief / 2), amount=lay.bore_bottom + 0.01 - lay.hex_bottom)).wrapped))
    if p.bore_depth > 0:
        mouth = p.bore_diameter / 2
        tools.append(Part((Pos(0, 0, lay.bore_bottom) * extrude(Circle(mouth), amount=p.bore_depth + 1)).wrapped))
    else:  # the hex goes up to the top
        mouth = p.hex_size / 2
        tools.append(_hex(p.hex_size, lay.bore_bottom, lay.length + 1))
    # The lead-in: a 45 degree countersink at the mouth.
    tools.append(Part((Pos(0, 0, lay.length - SOCKET_CHAMFER) * extrude(
        Circle(mouth), amount=SOCKET_CHAMFER + 0.1, taper=-45)).wrapped))
    return Part(body.cut(*tools).wrapped)


def build_holder_handle(p: HolderHandleParams) -> Compound:
    """The handle, upright in print orientation."""
    handle = Part(build_handle(p).wrapped)
    handle.label, handle.color = "handle", COLOUR
    return Compound(children=[handle], label="bit_holder_handle")


def bit_holder() -> Part:
    """The bought magnetic bit holder, for showing on the page (not printed), its shank's end at
    z = 0, pointing up: a 1/4" hex shank with a groove (for quick-release chucks) and a round tube
    with a hex hole for the bit."""
    corner = SHANK_SIZE / math.sqrt(3)
    shank = extrude(RegularPolygon(corner, 6), amount=HOLDER_SHANK + 1)
    # Chamfered end and the groove (centred 12 mm from the end, as on the photographed one).
    shank &= revolve(Plane.XZ * Polygon((0, 0), (corner - 0.5, 0), (corner + 30, 30.5), (0, 30.5), align=None), Axis.Z)
    groove = revolve(Plane.XZ * Polygon((2.4, 10.5), (5, 8.0), (5, 16.0), (2.4, 13.5), align=None), Axis.Z)
    shank -= groove
    t = HOLDER_TUBE_DIAMETER / 2
    tube = revolve(Plane.XZ * Polygon((0, HOLDER_SHANK), (t - 0.4, HOLDER_SHANK), (t, HOLDER_SHANK + 0.4),
                                      (t, HOLDER_LENGTH - 0.4), (t - 0.4, HOLDER_LENGTH), (0, HOLDER_LENGTH),
                                      align=None), Axis.Z)
    tube -= Pos(0, 0, HOLDER_LENGTH - 15) * extrude(RegularPolygon(6.45 / math.sqrt(3), 6), amount=16)
    return Part((shank + tube).wrapped)


def build_holder(p: HolderHandleParams) -> Compound:
    """The holder in its socket (its tube on the bore's floor) with a PH1 bit in it, for the
    page's preview (not in the files)."""
    lay = layout(p)
    lift = 0.02  # mm, so faces don't z-fight on the page
    base = lay.bore_bottom - HOLDER_SHANK + lift
    holder = Part((Pos(0, 0, base) * bit_holder()).wrapped)
    holder.label, holder.color = "holder", HOLDER_COLOUR
    bit = Part((Pos(0, 0, base + HOLDER_LENGTH - 15 + lift) * screw_bit()).wrapped)
    bit.label, bit.color = "bit", BIT_COLOUR
    return Compound(children=[holder, bit], label="holder")


def describe(p: HolderHandleParams) -> str:
    lay = layout(p)
    text = (f"Handle Ø{p.diameter:g} x {lay.length:g} mm, "
            f"{'diamond knurl' if p.knurl and p.knurl_depth > 0 else 'smooth'}"
            f"{f', the top {p.taper_length:g} mm tapered to Ø{p.tip_diameter:g} mm' if p.taper_length > 0 else ''}"
            f"{f', bottom edge chamfered {p.bottom_chamfer:g} mm' if p.bottom_chamfer > 0 else ''}. ")
    if p.bore_depth > 0:
        out = HOLDER_TUBE - p.bore_depth
        text += (f"Round bore Ø{p.bore_diameter:g} mm, {p.bore_depth:g} mm deep: the holder's {HOLDER_TUBE:g} mm tube "
                 f"(Ø{HOLDER_TUBE_DIAMETER:g}) rests on its floor and sticks out {out:g} mm. ")
    else:
        text += "No round bore: the holder's tube rests on the top face. "
    text += (f"Below it a hex socket {p.hex_size:g} mm across flats, {p.hex_depth:g} mm deep"
             f"{f' with Ø{p.hex_relief:g} mm corner reliefs' if p.hex_reliefs else ', sharp corners'}, for the "
             f"{HOLDER_SHANK:g} mm shank ({p.hex_depth - HOLDER_SHANK:+g} mm at its end). "
             f"Solid below the socket ({lay.hex_bottom:g} mm). Print with 100% infill.")
    return text


def main() -> None:
    ap = argparse.ArgumentParser(description="Screwdriver handle for a magnetic bit holder (STEP)")
    d = HolderHandleParams()
    for name, value in vars(d).items():
        if isinstance(value, bool):
            ap.add_argument(f"--{name.replace('_', '-')}", type=lambda s: s.lower() in ("1", "true", "yes"), default=value)
        else:
            ap.add_argument(f"--{name.replace('_', '-')}", type=type(value), default=value)
    ap.add_argument("--out", default="bit_holder_handle.step")
    args = vars(ap.parse_args())
    out = args.pop("out")
    p = HolderHandleParams(**args)
    export_step(build_holder_handle(p), out)
    print(describe(p))
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
