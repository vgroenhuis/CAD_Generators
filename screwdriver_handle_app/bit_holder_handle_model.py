"""
    Screwdriver handle for heavier work around a bought magnetic bit holder (a steel tube of
    10 x 35 mm with a 1/4" hex shank of 25 mm, 60 mm in all, a bit held in the tube's front end).

    The holder's shank and most of its tube go into the handle; the tube sticks out the last
    10 mm, so the bit can be changed as in a drill. No magnet and no storage holes: the handle is
    solid (printed with 100% infill) apart from the socket, a two-step hole from the top:
      * a round bore for the tube (`bore_diameter`, `bore_depth` deep), whose flat floor the
        tube's end rests on, with a small lead-in chamfer at its mouth
      * below it a hex socket for the shank (`hex_size` across flats, `hex_depth` deep, a little
        longer than the shank so the tube, not the shank's end, takes the push), optionally
        (`hex_reliefs`, off by default for a tight fit) with a round relief (`hex_relief` across)
        at each corner, as printed corners come out rounded
    Both are tight fits by default: with 100% infill a printed hole comes out about its nominal
    size, so 6.60 mm across flats grips a 6.35 mm (1/4") shank.

    The outside is the Screwdriver Handle's: a diamond knurl between smooth collars (here starting
    and ending in a groove, so every diamond is whole), a rounded top edge (or a taper to a
    narrower tip) and a flat bottom, which holds on to the bed. Printed upright, socket up: no
    supports (the socket's floors face up).

    With `cap` (on by default), a flattened dome (`cap_height` high, as wide as the handle) is
    screwed on the bottom, for the palm. It is printed dome up, so it gets a threaded hole, as
    does the handle's bottom, and a short printed threaded stud joins them: screw the stud into
    the handle until it stops, then the cap onto it until it meets the handle. (A threaded plug on
    the cap, or a stud on the handle, could not be printed without supports.) The threads have
    the Screwdriver Handle's rounded 2 mm pitch profile; the holes' ceilings are a 45 degree cone
    (the handle's) and a short flat bridge (the cap's).

    Can also be run standalone:  python bit_holder_handle_model.py --out handle.step
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass

from build123d import (
    Align, Axis, Box, Circle, Color, Compound, Line, Part, Plane, Polygon, Pos, RegularPolygon, Rot, Spline, Wire,
    export_step, extrude, make_face, revolve,
)

from screwdriver_handle_app.screwdriver_handle_model import (
    BIT_COLOUR, COLLAR_TOP, MIN_WALL, SOCKET_CHAMFER, TAPER_COLLAR, THREAD_DEPTH, TIP_ROUND, TOP_ROUND, _hex,
    _outer_rings, screw_bit, thread,
)

COLOUR = Color(0.85, 0.35, 0.2)
CAP_COLOUR = Color(0.3, 0.3, 0.32)
STUD_COLOUR = Color(0.55, 0.56, 0.6)
COLLAR_BOTTOM = 4.0  # mm of smooth grip at the bottom (without the cap)
COLLAR_ABOVE_THREAD = 3.0  # mm of smooth grip above the handle's threaded hole (with the cap)
HANDLE_THREAD = 7.0  # mm, the threaded hole in the handle's bottom
THREAD_INNER = 4.5  # mm, the holes' thread: crest radius (the root is THREAD_DEPTH further out)
CAP_SOLID = 2.0  # mm of the cap above its threaded hole, at the centre
STUD_GAP = 0.4  # mm, the stud is this much shorter than both holes, so the cap meets the handle
STUD_CHAMFER = 0.6  # mm, at both ends of the stud, so it starts easily
DOME_SHAPE = 3.0  # superellipse exponent of the cap's profile (2: an elliptic dome; higher: flatter)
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
    cap: bool = True  # a domed cap screwed on the bottom
    cap_height: float = 6.0
    thread_clearance: float = 0.3  # on the radius, between the stud and the holes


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
    return Layout(bore_bottom - p.hex_depth, bore_bottom, p.length,
                  HANDLE_THREAD + COLLAR_ABOVE_THREAD if p.cap else COLLAR_BOTTOM,
                  p.length - (p.taper_length + TAPER_COLLAR if p.taper_length > 0 else COLLAR_TOP))


def hex_radius(p: HolderHandleParams) -> float:
    """To the hex socket's corners, or the outside of their reliefs."""
    return p.hex_size / math.sqrt(3) + (p.hex_relief / 2 if p.hex_reliefs else 0.0)


def cap_hole(p: HolderHandleParams) -> float:
    """Depth of the cap's threaded hole."""
    return p.cap_height - CAP_SOLID


def stud_length(p: HolderHandleParams) -> float:
    return HANDLE_THREAD + cap_hole(p) - STUD_GAP


def handle_hole_top(p: HolderHandleParams) -> float:
    """The top of the cone above the handle's threaded hole."""
    return HANDLE_THREAD + THREAD_INNER + THREAD_DEPTH + 0.3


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
    if p.cap:
        if not 4 <= p.cap_height <= 20:
            raise ValueError("The cap's height must be between 4 and 20 mm.")
        if not 0 <= p.thread_clearance <= 1:
            raise ValueError("The thread clearance must be between 0 and 1 mm.")
        if THREAD_INNER + THREAD_DEPTH + MIN_WALL > p.diameter / 2 - (p.knurl_depth if p.knurl else 0):
            raise ValueError("The handle is too thin for the cap's thread: turn the cap off or make it wider.")
    r = p.diameter / 2
    grip = r - (p.knurl_depth if p.knurl else 0)  # the knurl's grooves
    widest = max(hex_radius(p), p.bore_diameter / 2 if p.bore_depth > 0 else 0)
    if widest > grip - MIN_WALL:
        raise ValueError(f"The socket is too wide for the handle: use a diameter of at least "
                         f"{math.ceil(2 * (widest + MIN_WALL + r - grip))} mm.")
    lay = layout(p)
    floor = handle_hole_top(p) + 3 if p.cap else 3
    if lay.hex_bottom < floor:
        raise ValueError(f"The handle is too short for the socket{' and the cap' if p.cap else ''}: make it at "
                         f"least {math.ceil(p.bore_depth + p.hex_depth + floor)} mm long.")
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
    r = p.diameter / 2
    if p.cap:
        # Two parts, joined at the end: a smooth bottom collar (a true solid of revolution) with
        # the threaded hole, and above it the knurled polyhedron. (Cutting the thread from the
        # polyhedron takes many times longer: its curved face is tested against many triangles.)
        split = lay.knurl_bottom - p.knurl_depth - 1.0
        collar = Part(revolve(Plane.XZ * Polygon((0, 0), (r, 0), (r, split), (0, split), align=None), Axis.Z).wrapped)
        body = _outer_rings(p, split, lay.length, (lay.knurl_bottom, lay.knurl_top), TOP_ROUND, full_diamonds=True)
        # The threaded hole: a threaded rod's shape (made longer and cut off with a plane: faces
        # bounded by the twisted extrusion's own end curve are tessellated wrongly), the thread
        # starting right at the bottom; above it a 45 degree cone, so it prints without supports.
        outer = THREAD_INNER + THREAD_DEPTH
        rod = thread(THREAD_INNER, outer, -1.0, HANDLE_THREAD + 1.0) - (
            Pos(0, 0, HANDLE_THREAD) * Box(4 * r, 4 * r, 2, align=(Align.CENTER, Align.CENTER, Align.MIN)))
        cone = Part(revolve(Plane.XZ * Polygon((0, HANDLE_THREAD - 0.01), (outer + 0.3, HANDLE_THREAD - 0.01),
                                               (0, handle_hole_top(p)), align=None), Axis.Z).wrapped)
        collar = collar.cut(rod, cone)
        if handle_hole_top(p) > split:
            body = body.cut(cone)
    else:
        collar = None
        body = _outer_rings(p, 0.0, lay.length, (lay.knurl_bottom, lay.knurl_top), TOP_ROUND, full_diamonds=True)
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
    body = body.cut(*tools)
    return Part((collar + body).wrapped) if collar is not None else Part(body.wrapped)


def build_cap(p: HolderHandleParams) -> Part:
    """The domed cap, flat face down (as printed), with a threaded hole in it from below."""
    validate(p)
    r, h, n = p.diameter / 2, p.cap_height, DOME_SHAPE
    # A superellipse quadrant: upright at the rim (flush with the handle), flat in the middle.
    steps = 24
    pts = [(r * math.cos(t) ** (2 / n), h * math.sin(t) ** (2 / n))
           for t in (math.pi / 2 * i / steps for i in range(steps + 1))]
    pts[-1] = (0.0, h)
    profile = Wire([Spline(*pts), Line((0, h), (0, 0)), Line((0, 0), (r, 0))])
    dome = revolve(Plane.XZ * make_face(profile), Axis.Z)
    depth = cap_hole(p)
    rod = thread(THREAD_INNER, THREAD_INNER + THREAD_DEPTH, -1.0, depth + 1.0) - (
        Pos(0, 0, depth) * Box(4 * r, 4 * r, 2, align=(Align.CENTER, Align.CENTER, Align.MIN)))
    return Part((dome - rod).wrapped)


def build_stud(p: HolderHandleParams) -> Part:
    """The threaded stud that joins the cap to the handle, upright (as printed)."""
    validate(p)
    c = p.thread_clearance
    inner, outer = THREAD_INNER - c, THREAD_INNER + THREAD_DEPTH - c
    length = stud_length(p)
    rod = thread(inner, outer, -1.0, length + 1.0)
    # Cut to length with planes (an intersection with the twisted extrusion fails), both ends
    # chamfered so the thread starts easily.
    e = STUD_CHAMFER
    box = Box(4 * outer, 4 * outer, 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
    ring = Plane.XZ * Polygon((outer - e, 0), (outer + 1, 0), (outer + 1, e + 1), align=None)
    rod = rod - (Pos(0, 0, length) * box) - (Pos(0, 0, -2) * box)
    rod = rod - revolve(ring, Axis.Z) - (Pos(0, 0, length) * Rot(180, 0, 0) * revolve(ring, Axis.Z))
    return Part(rod.wrapped)


def build_holder_handle(p: HolderHandleParams, assembled: bool = False) -> Compound:
    """The handle upright in print orientation, and with the cap its cap (dome up) and stud beside
    it; or, assembled, the cap screwed on the handle's bottom (for the page's preview)."""
    handle = Part(build_handle(p).wrapped)
    handle.label, handle.color = "handle", COLOUR
    parts = [handle]
    if p.cap:
        d = p.diameter
        if assembled:
            # The stud's bottom a whole number of pitches (2 mm) below the handle's bottom, so its
            # thread meshes with both holes' (all start at the same turn); the turned-over cap's
            # thread then meets it too (the thread's profile is symmetric).
            cap = Pos(0, 0, -0.02) * Rot(180, 0, 0) * build_cap(p)
            stud = Pos(0, 0, -2 * math.ceil((cap_hole(p) - 0.01) / 2)) * build_stud(p)
        else:
            cap = Pos(d + 6, 0, 0) * build_cap(p)
            stud = Pos(1.5 * d + 12 + THREAD_INNER, 0, 0) * build_stud(p)
        cap, stud = Part(cap.wrapped), Part(stud.wrapped)
        cap.label, cap.color = "cap", CAP_COLOUR
        stud.label, stud.color = "stud", STUD_COLOUR
        parts += [cap, stud]
    return Compound(children=parts, label="bit_holder_handle")


def build_assembled(p: HolderHandleParams) -> Compound:
    return build_holder_handle(p, assembled=True)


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
            f"{f', the top {p.taper_length:g} mm tapered to Ø{p.tip_diameter:g} mm' if p.taper_length > 0 else ''}. ")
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
    if p.cap:
        text += (f" Domed cap Ø{p.diameter:g} x {p.cap_height:g} mm, printed dome up, screwed on the bottom with a "
                 f"{stud_length(p):.1f} mm threaded stud (Ø{2 * (THREAD_INNER + THREAD_DEPTH - p.thread_clearance):.1f}, "
                 f"2 mm pitch; {HANDLE_THREAD:g} mm into the handle, {cap_hole(p):g} mm into the cap): screw the stud "
                 f"into the handle until it stops, then the cap onto it.")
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
