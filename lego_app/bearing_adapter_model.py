"""
    Lego Technic bearing beam: a ball bearing (by default an R188, the fidget spinner bearing,
    6.35 x 12.7 x 4.762 mm) in a Technic-compatible beam, with an adapter that puts its inner
    ring on a Technic axle. For an ultra-low-friction axle, e.g. a cart.

    Three parts, printed as laid out:
      - the beam: like a studless Technic liftarm (THICKNESS thick along its holes, WIDTH wide) whose
        middle swells round the bearing. Pin holes on the 8 mm grid on either side; the first
        two grid positions next to the bearing are left out, as their holes would cut into the
        bearing's seat. The bearing is pressed into a pocket from one face, against a lip on
        the other side that only touches its outer ring.
      - the hub adapter: a sleeve pressed into the bearing's bore, with a cross hole for a
        Technic axle, and a shoulder that only touches the inner ring and stands `spacer` out
        of the beam's lip face, so parts on the axle don't rub the beam.
      - a washer for the other face (the bearing is flush with it there): the same `spacer`
        thick, touching only the inner ring.

    Printed flat as laid out: the beam with its lip face down (the pocket opens upward), the
    adapter standing on its shoulder, the washer flat. No supports.

    Can also be run standalone:  python lego_app/bearing_adapter_model.py --holes-left 2 --holes-right 3 --out beam.step
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass

from build123d import (
    Align, Box, Circle, Compound, Cylinder, Part, Pos, Rectangle, Sketch, chamfer, export_step, extrude, fillet,
)

# Lego Technic dimensions (mm).
PITCH = 8.0  # hole spacing
THICKNESS = 7.8  # a liftarm's thickness along its holes
WIDTH = 7.8  # the beam's width (its rounded ends: WIDTH / 2 radius): 8 mm grid, less 0.2 clearance to the next part;
# walls of 0.75 mm beside the counterbores
PIN_HOLE = 4.8  # pin hole diameter
COUNTERBORE = (6.2, 0.8)  # the pin hole's recess in both faces: diameter, depth
AXLE = (4.8, 1.8)  # the axle's cross: across, arm width
SEAT_WALL = 1.6  # beam wall round the bearing
LIP = 0.85  # how far the lip under the bearing reaches in over its outer ring
SHOULDER = 1.65  # how far the adapter's shoulder stands out of the bearing's bore (stays on the inner ring)


@dataclass
class BearingParams:
    holes_left: int = 2  # pin holes on the left (-X) of the bearing
    holes_right: int = 2  # and on the right (+X)
    bearing_od: float = 12.7  # R188 (1/4 x 1/2 x 3/16 inch)
    bearing_id: float = 6.35
    bearing_width: float = 4.762
    seat_fit: float = 0.0  # added to the pocket's diameter (negative: tighter)
    hub_fit: float = 0.0  # added to the adapter sleeve's diameter (positive: tighter)
    pin_clearance: float = 0.1  # added to the pin holes (and their counterbores)
    axle_clearance: float = 0.1  # added to the axle cross (across and arm width)
    spacer: float = 0.5  # how far the adapter's shoulder and the washer stand out of the beam's faces


def validate(p: BearingParams) -> None:
    if not (0 <= p.holes_left <= 8 and 0 <= p.holes_right <= 8):
        raise ValueError("Pin holes on each side must be between 0 and 8.")
    if not 2.0 <= p.bearing_id < p.bearing_od - 2.0:
        raise ValueError("The bearing's bore must be at least 2 mm and at least 2 mm smaller than its outside diameter.")
    if p.bearing_od > 40:
        raise ValueError("The bearing's outside diameter must be 40 mm at most.")
    if not 1.0 <= p.bearing_width <= THICKNESS - 1.0:
        raise ValueError(f"The bearing's width must be between 1 and {THICKNESS - 1.0:g} mm (the beam is {THICKNESS:g} mm thick).")
    if p.bearing_id + p.hub_fit - (AXLE[0] + p.axle_clearance) < 0.8:
        raise ValueError("The bearing's bore leaves less than 0.4 mm of wall round the axle's cross.")
    for name, v, lo, hi in (("Seat fit", p.seat_fit, -0.5, 0.5), ("Hub fit", p.hub_fit, -0.5, 0.5),
                            ("Pin clearance", p.pin_clearance, -0.3, 0.6), ("Axle clearance", p.axle_clearance, -0.3, 0.6),
                            ("Spacer", p.spacer, 0.2, 3.0)):
        if not lo <= v <= hi:
            raise ValueError(f"{name} must be between {lo:g} and {hi:g} mm.")


def _first_hole(p: BearingParams) -> int:
    """The first grid position (in pitches from the bearing) whose pin hole, with its
    counterbore, keeps at least 1 mm from the bearing's seat."""
    seat_r = (p.bearing_od + p.seat_fit) / 2
    k = 1
    while k * PITCH - (COUNTERBORE[0] + p.pin_clearance) / 2 - seat_r < 1.0:
        k += 1
    return k


def hole_positions(p: BearingParams) -> list[float]:
    k0 = _first_hole(p)
    return [-(k0 + i) * PITCH for i in reversed(range(p.holes_left))] + [(k0 + i) * PITCH for i in range(p.holes_right)]


def build_beam(p: BearingParams) -> Part:
    """The beam, lip face on z = 0, the bearing's pocket open at z = THICKNESS."""
    xs = hole_positions(p)
    r_mid = (p.bearing_od + p.seat_fit) / 2 + SEAT_WALL
    outline: Sketch = Circle(r_mid)
    if xs:
        x0, x1 = min(min(xs), 0.0), max(max(xs), 0.0)  # the bar, from the outermost hole on either side
        outline = outline + Pos((x0 + x1) / 2, 0) * Rectangle(x1 - x0, WIDTH)
        for x in (x0, x1):
            if x:
                outline = outline + Pos(x, 0) * Circle(WIDTH / 2)
        # Round the inside corners where the bar meets the middle.
        corners = [v for v in outline.vertices() if abs(abs(v.Y) - WIDTH / 2) < 1e-6 and abs(v.X) < r_mid + 1e-6]
        if corners:
            outline = fillet(corners, 2.0)
    beam = extrude(outline, amount=THICKNESS)
    # The bearing's pocket, its lip and a lead-in chamfer.
    seat_d = p.bearing_od + p.seat_fit
    lip_z = THICKNESS - p.bearing_width
    pocket = Pos(0, 0, lip_z) * Cylinder(seat_d / 2, p.bearing_width + 0.01, align=(Align.CENTER, Align.CENTER, Align.MIN))
    lead = Pos(0, 0, THICKNESS - 0.4) * extrude(Circle(seat_d / 2), amount=0.41, taper=-45)
    through = Pos(0, 0, -0.01) * Cylinder(seat_d / 2 - LIP, THICKNESS + 0.02, align=(Align.CENTER, Align.CENTER, Align.MIN))
    beam = beam - pocket - lead - through
    # Pin holes with their counterbores in both faces.
    d_pin = PIN_HOLE + p.pin_clearance
    d_cb, cb_depth = COUNTERBORE[0] + p.pin_clearance, COUNTERBORE[1]
    for x in xs:
        beam = beam - Pos(x, 0, -0.01) * Cylinder(d_pin / 2, THICKNESS + 0.02, align=(Align.CENTER, Align.CENTER, Align.MIN))
        for z in (-0.01, THICKNESS - cb_depth):
            beam = beam - Pos(x, 0, z) * Cylinder(d_cb / 2, cb_depth + 0.01, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return Part(beam.wrapped)


def _axle_cross(p: BearingParams, height: float) -> Part:
    across, arm = AXLE[0] + p.axle_clearance, AXLE[1] + p.axle_clearance
    a = Box(across, arm, height + 0.02, align=(Align.CENTER, Align.CENTER, Align.MIN))
    b = Box(arm, across, height + 0.02, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return Part(Pos(0, 0, -0.01) * (a + b))


def shoulder_diameter(p: BearingParams) -> float:
    return p.bearing_id + SHOULDER


def build_adapter(p: BearingParams) -> Part:
    """The hub adapter standing on its shoulder (z = 0): the shoulder fills the beam's lip
    hole up to the bearing and stands `spacer` out of the beam; the sleeve above goes through
    the bearing, ending flush with its far face."""
    shoulder_h = THICKNESS - p.bearing_width + p.spacer
    shoulder = Cylinder(shoulder_diameter(p) / 2, shoulder_h, align=(Align.CENTER, Align.CENTER, Align.MIN))
    sleeve_d = p.bearing_id + p.hub_fit
    sleeve = Pos(0, 0, shoulder_h) * Cylinder(sleeve_d / 2, p.bearing_width, align=(Align.CENTER, Align.CENTER, Align.MIN))
    body = shoulder + sleeve
    try:  # a lead-in at the sleeve's top, to start it in the bearing
        top = body.edges().group_by()[-1]
        body = chamfer(top, 0.3)
    except Exception:
        pass
    return Part((body - _axle_cross(p, shoulder_h + p.bearing_width)).wrapped)


def build_washer(p: BearingParams) -> Part:
    ring = Cylinder(shoulder_diameter(p) / 2, p.spacer, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return Part((ring - _axle_cross(p, p.spacer)).wrapped)


def build_bearing_beam(p: BearingParams) -> Compound:
    """The three parts laid out for printing, one body each (labelled)."""
    validate(p)
    beam = build_beam(p)
    y = (p.bearing_od + p.seat_fit) / 2 + SEAT_WALL + 3.0 + shoulder_diameter(p) / 2
    adapter = Pos(-shoulder_diameter(p) / 2 - 1.5, -y, 0) * build_adapter(p)
    washer = Pos(shoulder_diameter(p) / 2 + 1.5, -y, 0) * build_washer(p)
    children = []
    for part, label in ((beam, "beam"), (adapter, "hub_adapter"), (washer, "washer")):
        part = Part(part.wrapped)
        part.label = label
        children.append(part)
    return Compound(children=children, label="lego_bearing_beam")


def build_bearing(p: BearingParams) -> Part:
    """The ball bearing (bought, for the assembled view): an outer and an inner ring with a
    shield between them, sunk a little, standing on the XY plane."""
    od, bore, w = p.bearing_od, p.bearing_id, p.bearing_width
    ring = (od - bore) / 2 * 0.28  # each ring's wall
    outer = Cylinder(od / 2, w, align=(Align.CENTER, Align.CENTER, Align.MIN)) - Cylinder(od / 2 - ring, 3 * w)
    inner = Cylinder(bore / 2 + ring, w, align=(Align.CENTER, Align.CENTER, Align.MIN)) - Cylinder(bore / 2, 3 * w)
    shield = Pos(0, 0, 0.3) * (Cylinder(od / 2 - ring, w - 0.6, align=(Align.CENTER, Align.CENTER, Align.MIN))
                               - Cylinder(bore / 2 + ring, 3 * w))
    return Part((outer + inner + shield).wrapped)


def build_assembled(p: BearingParams, cut: bool = False) -> Compound:
    """The beam (lip face down) with the bearing, the adapter and the washer in place, one body
    each (labelled), for the preview; cut: only the half at +Y (cut along the beam's axis), to
    see inside."""
    validate(p)
    parts = ((build_beam(p), "beam"),
             (Pos(0, 0, THICKNESS - p.bearing_width) * build_bearing(p), "bearing"),  # flush with the open face, on the lip
             (Pos(0, 0, -p.spacer) * build_adapter(p), "hub_adapter"),
             (Pos(0, 0, THICKNESS) * build_washer(p), "washer"))
    children = []
    keep = Pos(0, 500, 0) * Box(1000, 1000, 1000)
    for part, label in parts:
        part = Part((part & keep).wrapped) if cut else Part(part.wrapped)
        part.label = label
        children.append(part)
    return Compound(children=children, label="lego_bearing_assembled")


def describe(p: BearingParams) -> str:
    xs = hole_positions(p)
    r_mid = (p.bearing_od + p.seat_fit) / 2 + SEAT_WALL
    length = max(max(xs, default=0) + WIDTH / 2, r_mid) + max(-min(xs, default=0) + WIDTH / 2, r_mid)
    holes = (f"{p.holes_left} pin hole{'s' if p.holes_left != 1 else ''} on the left and {p.holes_right} on the right, "
             f"starting {_first_hole(p) * PITCH:g} mm from the bearing (the grid positions nearer to it are left out)"
             if xs else "no pin holes")
    return (f"Beam {length:g} mm long, {THICKNESS:g} mm thick, with {holes}. Bearing {p.bearing_id:g} x {p.bearing_od:g} x "
            f"{p.bearing_width:g} mm in a {p.bearing_od + p.seat_fit:g} mm pocket (lip {p.bearing_od + p.seat_fit - 2 * LIP:g} mm); "
            f"hub adapter {p.bearing_id + p.hub_fit:g} mm, its shoulder and the washer {shoulder_diameter(p):g} mm, "
            f"{p.spacer:g} mm out of the beam's faces. Axle cross {AXLE[0] + p.axle_clearance:g} x {AXLE[1] + p.axle_clearance:g} mm, "
            f"pin holes {PIN_HOLE + p.pin_clearance:g} mm.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Lego Technic bearing beam (STEP)")
    d = BearingParams()
    ap.add_argument("--holes-left", type=int, default=d.holes_left)
    ap.add_argument("--holes-right", type=int, default=d.holes_right)
    ap.add_argument("--bearing-od", type=float, default=d.bearing_od)
    ap.add_argument("--bearing-id", type=float, default=d.bearing_id)
    ap.add_argument("--bearing-width", type=float, default=d.bearing_width)
    ap.add_argument("--seat-fit", type=float, default=d.seat_fit)
    ap.add_argument("--hub-fit", type=float, default=d.hub_fit)
    ap.add_argument("--pin-clearance", type=float, default=d.pin_clearance)
    ap.add_argument("--axle-clearance", type=float, default=d.axle_clearance)
    ap.add_argument("--spacer", type=float, default=d.spacer)
    ap.add_argument("--out", default="lego_bearing_beam.step")
    a = ap.parse_args()
    p = BearingParams(a.holes_left, a.holes_right, a.bearing_od, a.bearing_id, a.bearing_width, a.seat_fit, a.hub_fit, a.pin_clearance,
                      a.axle_clearance, a.spacer)
    export_step(build_bearing_beam(p), a.out)
    print(describe(p))
    print(f"Wrote {a.out}")


if __name__ == "__main__":
    main()
