"""
    Pneumatic cylinder with X-ring seals, ported from the lab's OpenSCAD model (cylinder_curved.scad).

    Parts (all 3D printed except the two X-rings):
      * body: the cylinder tube with a closed bottom, a square flange at the bottom whose
        mounting hole (along y) is the origin and which is slotted like a clevis so a rod eye
        can swing +-60 degrees in it, a slanted air port through the bottom plate, and at the
        top a side block with a socket for the top air tube (the tube enters from below,
        parallel to the cylinder) and a channel into the bore;
      * cap: glued onto the top of the body; it holds the top X-ring (rod seal) and covers the
        side block;
      * piston top: the rod with a mounting hole and a rounded end, and the upper flange of the
        piston seal groove; a square socket at its bottom takes the pin of
      * piston bottom: the lower flange and the seat of the bottom X-ring (piston seal), with a
        square, slightly tapered pin that is pressed into the piston top.

    By default the cylinder is straight (its axis is the z axis). With a radius of curvature
    the axis is an arc in the xz plane, curving towards -x around the line x = -R, z = lift
    (parallel to y): the body, the rod and the piston travel follow that arc, which fits a
    cylinder into a curved space such as a finger joint. All positions along the axis are
    arc lengths along its centre line.

    Fixes compared with the OpenSCAD original: top_flange_height and piston_flange_thickness
    are taken from the parameters (they referred to themselves), the unused and undefined
    mounting_hole_spacing is gone, the lowest piston position of a curved cylinder is exact
    (the OpenSCAD estimate let the lower flange dip into the bottom), and the bottom plate no longer leaves a 0.001 mm skin
    at the bottom of the bore.

    Can also be run standalone:  python cylinder_model.py --radius 40 --out cylinder.step
    (--json finger1.json reads the parameters from the "cylinder" struct of such a file).
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass, fields, replace
from types import SimpleNamespace

from build123d import (
    Align, Axis, Box, Circle, Color, Compound, Cone, Cylinder, Location, Part, Plane, Polygon, Pos, Rectangle,
    Rot, export_step, extrude, revolve,
)

BODY_COLOR = Color(0.35, 0.55, 0.82)
CAP_COLOR = Color(0.72, 0.74, 0.78)
PISTON_TOP_COLOR = Color(0.9, 0.6, 0.25)
PISTON_BOTTOM_COLOR = Color(0.8, 0.45, 0.2)
XRING_COLOR = Color(0.13, 0.13, 0.13)
PRINT_GAP = 4.0  # mm between parts in the print layout
ASSEMBLY_GAP = 0.01  # mm between touching parts in the assembled view (against z-fighting)
MIN = (Align.CENTER, Align.CENTER, Align.MIN)
MAX = (Align.CENTER, Align.CENTER, Align.MAX)


@dataclass
class CylinderParams:
    # X-rings (names as in the OpenSCAD model and its JSON files)
    top_x_ring_id: float = 7.66  # rod seal; the rod has this diameter
    top_x_ring_thickness: float = 1.78
    bottom_x_ring_id: float = 10.82  # piston seal; the bore is its outer diameter
    bottom_x_ring_thickness: float = 1.78
    # Cylinder
    cylinder_height: float = 20.0  # length of the bore along its axis (arc length when curved)
    radius_of_curvature: float = 0.0  # 0 = straight
    wall_thickness: float = 0.81
    cylinder_bottom_thickness: float = 1.2
    top_flange_height: float = 7.0  # height of the side block with the top air tube socket
    # Piston
    piston_flange_thickness: float = 0.8
    piston_pin_height: float = 5.0
    # Holes
    mounting_hole_diameter: float = 2.0
    mounting_hole_wall_thickness: float = 1.5  # around the rod's mounting hole
    pneumatic_tube_diameter: float = 2.0  # outer diameter of the air tubes (socket diameter)
    air_inlet_diameter: float = 1.5
    # Parts in the print layout
    body: bool = True
    cap: bool = True
    piston: bool = True


GEOMETRY_FIELDS = tuple(f.name for f in fields(CylinderParams) if f.type in ("float", float))


def curved(p: CylinderParams) -> bool:
    return p.radius_of_curvature > 0


def dims(p: CylinderParams) -> SimpleNamespace:
    """The derived dimensions (as in the OpenSCAD model), in mm; s_* are positions along the axis."""
    d = SimpleNamespace()
    d.bore = p.bottom_x_ring_id + 2 * p.bottom_x_ring_thickness
    d.cyl_d = d.bore + 2 * p.wall_thickness
    d.flange_size = math.ceil(d.cyl_d)
    d.flange_height = p.mounting_hole_diameter + 3
    d.flange_top = p.mounting_hole_diameter / 2 + 2  # above the mounting hole
    d.lift = p.cylinder_bottom_thickness + d.flange_top  # bottom of the bore, above the mounting hole
    d.top_tube_depth = p.top_flange_height - 1 - p.air_inlet_diameter
    d.cap_height = p.top_x_ring_thickness / 2 + 0.8  # above the top of the body
    d.cap_ring_space = 0.2
    d.cap_ring_cover = 0.8
    d.total_height = p.cylinder_height + d.cap_height
    d.rod = p.top_x_ring_id
    d.pin = d.rod / 2
    d.rod_end_d = p.mounting_hole_diameter + 2 * p.mounting_hole_wall_thickness
    half_seal = p.bottom_x_ring_thickness / 2
    # Lowest and highest piston position (centre of the bottom X-ring). When curved, the clearance
    # is kept on the side where it is tightest: inside the bend at the bottom, outside at the top.
    min_dist = half_seal + p.piston_flange_thickness
    max_dist = (half_seal + p.piston_flange_thickness + p.top_x_ring_thickness / 2 + d.cap_ring_space
                + d.cap_ring_cover + 0.5)
    if curved(p):  # the lower flange's edge on the inside of the bend just touches the bottom
        r = p.radius_of_curvature
        d.s_min = r * math.atan(min_dist / (r - (d.bore - 0.6) / 2))
    else:
        d.s_min = min_dist
    d.s_max = p.cylinder_height - _centre_length(p, max_dist, d.bore / 2 - 1)
    d.stroke = d.s_max - d.s_min
    # Rod: mounting hole and end above the top of the body, with the piston at its lowest.
    d.hole_above_top = d.cap_height + 1.5 * p.mounting_hole_diameter
    d.rod_above_top = d.hole_above_top + d.rod_end_d / 2
    return d


def _centre_length(p: CylinderParams, dist: float, offset: float) -> float:
    """Arc length on the centre line for `dist` along a line `offset` mm outward from it."""
    if not curved(p):
        return dist
    r = p.radius_of_curvature
    return dist * r / (r + offset)


def validate(p: CylinderParams) -> None:
    for name in GEOMETRY_FIELDS:
        if name != "radius_of_curvature" and not getattr(p, name) > 0:
            raise ValueError(f"{name.replace('_', ' ').capitalize()} must be greater than 0.")
    if p.radius_of_curvature < 0:
        raise ValueError("The radius of curvature must be 0 (straight) or positive.")
    d = dims(p)
    if p.top_x_ring_id + 2 * p.top_x_ring_thickness + 1 > d.bore:
        raise ValueError("The top X-ring must be at least 1 mm smaller (outer diameter) than the bore "
                         f"({d.bore:g} mm, the bottom X-ring's outer diameter).")
    if p.mounting_hole_diameter >= d.rod - 1:
        raise ValueError(f"The mounting hole must be at least 1 mm smaller than the rod ({d.rod:g} mm).")
    if p.pneumatic_tube_diameter + 1 > p.top_flange_height or d.top_tube_depth <= 0:
        raise ValueError("The top flange must be higher than the air inlet plus 1 mm.")
    if p.air_inlet_diameter > p.pneumatic_tube_diameter:
        raise ValueError("The air inlet must not be wider than the tube.")
    if p.top_flange_height > p.cylinder_height - 2:
        raise ValueError("The top flange must be at least 2 mm lower than the cylinder.")
    if curved(p):
        if p.radius_of_curvature < d.cyl_d:
            raise ValueError(f"The radius of curvature must be 0 (straight) or at least the cylinder diameter ({d.cyl_d:g} mm).")
        if p.cylinder_height / p.radius_of_curvature > math.pi * 0.75:
            raise ValueError("The cylinder may bend at most 135 degrees: make it shorter or the radius larger.")
    if d.stroke < 1:
        raise ValueError("The cylinder is too short for any stroke: make it longer.")
    socket = p.piston_pin_height + p.bottom_x_ring_thickness / 2 + 1  # from the piston centre
    if socket + 2 > p.cylinder_height + d.hole_above_top - p.mounting_hole_diameter / 2 - d.s_min:
        raise ValueError("The piston pin is too long for the rod (its socket would reach the mounting hole).")


# --- Placement along the (straight or curved) axis ---

def frame(p: CylinderParams, s: float) -> Location:
    """Frame at arc length s along the axis from the bottom of the bore: z along the axis,
    x outward from the bend (when curved), origin on the axis."""
    d_lift = dims(p).lift
    if not curved(p):
        return Location((0, 0, d_lift + s))
    r = p.radius_of_curvature
    return Pos(-r, 0, d_lift) * Rot(0, -math.degrees(s / r), 0) * Pos(r, 0, 0)


def axis_point(p: CylinderParams, s: float) -> tuple[float, float]:
    """(x, z) of the point at arc length s on the axis."""
    lift = dims(p).lift
    if not curved(p):
        return (0.0, lift + s)
    r = p.radius_of_curvature
    return (r * math.cos(s / r) - r, lift + r * math.sin(s / r))


def tube(p: CylinderParams, diameter: float, s0: float, s1: float) -> Part:
    """Solid round bar of `diameter` along the axis from s0 to s1."""
    if not curved(p):
        return frame(p, s0) * Cylinder(diameter / 2, s1 - s0, align=MIN)
    r = p.radius_of_curvature
    lift = dims(p).lift
    profile = frame(p, s0) * Circle(diameter / 2)
    return revolve(profile, Axis((-r, 0, lift), (0, -1, 0)), math.degrees((s1 - s0) / r))


# --- X-ring ---

def x_ring(inner_d: float, thickness: float) -> Part:
    """X-ring (four lobes), centred on z = 0 around the z axis."""
    lobe_offset, lobe_r = thickness * 0.22, thickness * 0.28
    xc = inner_d / 2 + thickness / 2
    section = Pos(xc, 0) * Rectangle(2 * lobe_offset, 2 * lobe_offset)
    for sx in (-1, 1):
        for sy in (-1, 1):
            section += Pos(xc + sx * lobe_offset, sy * lobe_offset) * Circle(lobe_r)
    return revolve(Plane.XZ * section, Axis.Z)


# --- Body ---

def _block(x0, x1, y0, y1, z0, z1) -> Box:
    return Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * Box(x1 - x0, y1 - y0, z1 - z0)


def build_body(p: CylinderParams) -> Part:
    d = dims(p)
    L, td, ad, fs = p.cylinder_height, p.pneumatic_tube_diameter, p.air_inlet_diameter, d.flange_size
    top = frame(p, L)
    body = tube(p, d.cyl_d, 0, L)
    # Side block at the top, for the top air tube.
    body += top * _block(0, d.cyl_d / 2 + td + 1, -(td + 2) / 2, (td + 2) / 2, -p.top_flange_height, 0)
    # Bottom plate, flange and the transition from the square flange to the round tube.
    body += _block(-fs / 2, fs / 2, -fs / 2, fs / 2, d.flange_top - d.flange_height, d.lift)
    body += Pos(0, 0, d.lift) * (
        _block(-fs / 2, fs / 2, -fs / 2, fs / 2, 0, fs)
        & Cone(fs * math.sqrt(2) / 2, fs * math.sqrt(2) / 4, fs * math.sqrt(2) / 4, align=MIN)
    )

    # Bore, open at the top (a little beyond it).
    body -= tube(p, d.bore, 0, L + 1)
    # Top air tube socket (from below) and inlet channel into the bore.
    xt = d.cyl_d / 2 + td / 2
    z0 = -p.top_flange_height - 0.1
    body -= top * Pos(xt, 0, z0) * Cylinder(ad / 2, -1 - z0, align=MIN)
    body -= top * Pos(xt, 0, z0) * Cylinder(td / 2, d.top_tube_depth + 0.1, align=MIN)
    body -= top * Pos(0, 0, -ad / 2 - 1) * Rot(0, 90, 0) * Cylinder(ad / 2, xt + ad / 2, align=MIN)
    # Mounting hole, and the clevis slot in which a rod eye swings +-60 degrees.
    slot_w = d.rod + 0.2
    eye_w = d.rod_end_d / 2 + 0.25
    body -= Rot(90, 0, 0) * Cylinder(p.mounting_hole_diameter / 2, fs + 2)
    body -= Rot(90, 0, 0) * Cylinder(eye_w, slot_w)
    for angle in (-60, 60):
        body -= Rot(0, angle, 0) * Box(2 * eye_w, slot_w, d.cyl_d, align=MAX)
    # Bottom air port: a tube hole through the bottom plate, slanted 15 degrees outward.
    h = p.cylinder_bottom_thickness + 2 * d.flange_height + 2
    body -= (Pos(0, 0, d.flange_height / 2) * Rot(0, -15, 0) * Pos(0, 0, -d.flange_height / 2)
             * Pos(d.bore / 2 - td / 2, 0, d.lift - h + 1) * Cylinder(td / 2, h, align=MIN))
    return body


# --- Cap ---

def _rod_passage_end(p: CylinderParams) -> float:
    """Where the rod passage through the cap ends (well beyond the cap)."""
    d = dims(p)
    if curved(p):
        return p.cylinder_height + min(p.radius_of_curvature * math.pi / 4, 3 * d.total_height)
    return p.cylinder_height + d.cap_height + 1


def _body_near_cap(p: CylinderParams, gap: float) -> Part:
    """The body where it meets the cap (wall and side block), grown by `gap` on every side."""
    d = dims(p)
    td, L = p.pneumatic_tube_diameter, p.cylinder_height
    block = frame(p, L) * _block(-gap, d.cyl_d / 2 + td + 1 + gap, -(td + 2) / 2 - gap, (td + 2) / 2 + gap,
                                 -p.top_flange_height - gap, gap)
    return tube(p, d.cyl_d + 2 * gap, 0, L + gap) + block - tube(p, d.bore - 2 * gap, -1, L + 1)


def build_cap(p: CylinderParams, body: Part | None = None, gap: float = 0.0) -> Part:
    """gap > 0 (for the assembled view): the cap stays that far from the body, so their touching
    faces do not z-fight in a render."""
    d = dims(p)
    td, t = p.pneumatic_tube_diameter, p.top_x_ring_thickness
    top = frame(p, p.cylinder_height)
    cap = top * Cylinder(d.cyl_d / 2, d.cap_height, align=MIN)
    cap += top * _block(0, d.cyl_d / 2 + td + 1 - max(gap, 0.001), -td / 2 - 2, td / 2 + 2, -1, d.cap_height)
    cap += top * Pos(0, 0, -1) * Cylinder((d.cyl_d + d.bore) / 4, 1.1, align=MIN)
    cone_bottom = -t / 2 - d.cap_ring_space - d.cap_ring_cover
    cap += top * Pos(0, 0, cone_bottom) * Cone((d.bore - 2) / 2, d.bore / 2, t / 2 + 1.1, align=MIN)

    if gap > 0:
        cap -= _body_near_cap(p, gap)
    else:
        cap -= body if body is not None else build_body(p)
    # Groove for the X-ring, and the hole below it through which the ring is put in.
    ring_od = p.top_x_ring_id + 2 * t
    z_ring = -t / 2 - 0.2
    cap -= top * Pos(0, 0, z_ring) * Cylinder(ring_od / 2, t + d.cap_ring_space, align=MIN)
    cap -= top * Pos(0, 0, z_ring - 2) * Cylinder((ring_od - 0.8) / 2, 2.1, align=MIN)
    # Rod passage, and room for the piston at its highest.
    cap -= tube(p, d.rod + 0.4, 0, _rod_passage_end(p))
    cap -= frame(p, d.s_max) * Cylinder(d.bore / 2, p.bottom_x_ring_thickness / 2 + p.piston_flange_thickness, align=MIN)
    return cap


# --- Piston ---

def hole_position(p: CylinderParams, s_piston: float) -> float:
    """Arc length of the rod's mounting hole, with the piston (bottom X-ring centre) at s_piston."""
    d = dims(p)
    return s_piston + p.cylinder_height + d.hole_above_top - d.s_min


def build_piston_top(p: CylinderParams, s_piston: float) -> Part:
    """The rod with the upper piston flange, the piston at s_piston."""
    d = dims(p)
    half_seal = p.bottom_x_ring_thickness / 2
    f = frame(p, s_piston)
    s_end = s_piston + p.cylinder_height + d.rod_above_top - d.s_min
    piston = tube(p, d.rod, s_piston, s_end)
    piston += f * Pos(0, 0, half_seal) * Cone((d.bore - 0.2) / 2, (d.bore - 0.6) / 2, p.piston_flange_thickness, align=MIN)

    # Mounting hole, and the rounded end around it: a circle around the hole with 45-degree
    # tangents down to the rod's sides, across the rod (like the OpenSCAD model).
    hole = frame(p, hole_position(p, s_piston))
    piston -= hole * Rot(90, 0, 0) * Cylinder(p.mounting_hole_diameter / 2, d.rod + 2)
    rf = d.rod_end_d / 2
    a = rf / math.sqrt(2)  # the 45-degree tangent points are (+-a, a)
    w = max(d.rod / 2, rf) + 0.5
    keep = Pos(0, 0) * Circle(rf) + Polygon((-w, -w), (w, -w), (w, 2 * a - w), (a, a), (-a, a), (-w, 2 * a - w), align=None)
    keep_solid = extrude(Plane.XZ * keep, amount=w, both=True)
    piston -= hole * (_block(-w, w, -w, w, -w, rf + 2 * w) - keep_solid)
    # Below the top of the bottom X-ring is the piston bottom; square socket for its pin.
    piston -= f * Pos(0, 0, -1) * Cylinder(d.cyl_d / 2, half_seal + 1, align=MIN)
    piston -= f * Box(d.pin + 0.1, d.pin + 0.1, p.piston_pin_height + half_seal + 1, align=MIN)
    return piston


def build_piston_bottom(p: CylinderParams, s_piston: float, gap: float = 0.0) -> Part:
    """Seat of the bottom X-ring with the lower flange and the pin, the piston at s_piston.
    gap > 0 (for the assembled view): the seat ends that far below the piston top."""
    d = dims(p)
    half_seal = p.bottom_x_ring_thickness / 2
    ph = p.piston_pin_height / 2
    piston = Pos(0, 0, -half_seal) * Cylinder(p.bottom_x_ring_id / 2, 2 * half_seal - gap, align=MIN)
    piston += Pos(0, 0, -half_seal - p.piston_flange_thickness) * Cone(
        (d.bore - 0.6) / 2, (d.bore - 0.2) / 2, p.piston_flange_thickness, align=MIN)
    piston += Pos(0, 0, half_seal - gap) * Box(d.pin, d.pin, ph + gap, align=MIN)
    taper = math.degrees(math.atan(0.05 * d.pin / ph))  # to 90 % of the width at the end
    piston += extrude(Plane.XY.offset(half_seal + ph) * Rectangle(d.pin, d.pin), amount=ph, taper=taper)
    return frame(p, s_piston) * piston


# --- Layouts ---

def _named(part, name: str, color: Color) -> Part:
    part = Part(part.wrapped)
    part.label, part.color = name, color
    return part


def build_assembly(p: CylinderParams) -> Compound:
    """All parts in place, the piston at its lowest, ASSEMBLY_GAP off the bottom of the bore
    (see motion() for moving it)."""
    validate(p)
    d = dims(p)
    g = ASSEMBLY_GAP
    s0 = d.s_min + g  # the piston just off the bottom of the bore
    # Parts that touch are kept ASSEMBLY_GAP apart (X-rings slightly thinner), so their shared
    # faces do not z-fight in the preview; the print files have the exact parts.
    children = [
        _named(build_body(p), "body", BODY_COLOR),
        _named(build_cap(p, gap=g), "cap", CAP_COLOR),
        _named(frame(p, p.cylinder_height) * x_ring(p.top_x_ring_id + 2 * g, p.top_x_ring_thickness - 4 * g), "x_ring_top", XRING_COLOR),
        _named(build_piston_top(p, s0), "piston_top", PISTON_TOP_COLOR),
        _named(build_piston_bottom(p, s0, gap=g), "piston_bottom", PISTON_BOTTOM_COLOR),
        _named(frame(p, s0) * x_ring(p.bottom_x_ring_id + 2 * g, p.bottom_x_ring_thickness - 4 * g), "x_ring_bottom", XRING_COLOR),
    ]
    return Compound(children=children, label="pneumatic_cylinder_assembly")


MOVING_PARTS = ("piston_top", "piston_bottom", "x_ring_bottom")


def motion(p: CylinderParams) -> dict:
    """How the moving parts of build_assembly() go from the lowest to the highest piston position
    (assembly frame, mm, Z up): a translation along z, or a turn about the bend's axis."""
    d = dims(p)
    if not curved(p):
        return {"parts": list(MOVING_PARTS), "kind": "translate", "direction": [0, 0, 1], "travel": d.stroke}
    return {
        "parts": list(MOVING_PARTS), "kind": "rotate", "pivot": [-p.radius_of_curvature, 0, d.lift],
        "axis": [0, -1, 0], "angle": math.degrees(d.stroke / p.radius_of_curvature),
    }


def build_print_layout(p: CylinderParams) -> Compound:
    """The selected parts in print orientation, side by side along x on z = 0: the body standing
    on its flange, the cap upside down, the piston top standing on its flange (rod up) and the
    piston bottom on its lower flange (pin up). The X-rings are bought, not printed."""
    validate(p)
    d = dims(p)
    parts = []
    body = build_body(p)
    if p.body:
        parts.append(_named(body, "body", BODY_COLOR))
    if p.cap:
        cap = Rot(180, 0, 0) * frame(p, p.cylinder_height).inverse() * build_cap(p, body)
        parts.append(_named(cap, "cap", CAP_COLOR))
    if p.piston:
        to_origin = frame(p, d.s_min).inverse()
        parts.append(_named(to_origin * build_piston_top(p, d.s_min), "piston_top", PISTON_TOP_COLOR))
        parts.append(_named(to_origin * build_piston_bottom(p, d.s_min), "piston_bottom", PISTON_BOTTOM_COLOR))
    if not parts:
        raise ValueError("Select at least one part to print.")
    placed, x = [], 0.0
    for part in parts:
        bb = part.bounding_box()
        moved = Pos(x - bb.min.X, -(bb.min.Y + bb.max.Y) / 2, -bb.min.Z) * part
        moved.label, moved.color = part.label, part.color
        placed.append(moved)
        x += bb.max.X - bb.min.X + PRINT_GAP
    shift = (x - PRINT_GAP) / 2
    for part in placed:
        part.position -= (shift, 0, 0)
    return Compound(children=placed, label="pneumatic_cylinder")


# --- Summary ---

def info(p: CylinderParams) -> dict:
    d = dims(p)
    lo = axis_point(p, hole_position(p, d.s_min))
    hi = axis_point(p, hole_position(p, d.s_max))
    area = math.pi * d.bore ** 2 / 4  # mm^2; 1 bar = 0.1 N/mm^2
    rod_area = math.pi * d.rod ** 2 / 4
    return {
        "bore": d.bore, "cylinder_diameter": d.cyl_d, "flange_size": d.flange_size, "total_height": d.total_height,
        "stroke": d.stroke, "stroke_angle": math.degrees(d.stroke / p.radius_of_curvature) if curved(p) else None,
        "efficiency": d.stroke / d.total_height, "push_force_per_bar": area * 0.1,
        "pull_force_per_bar": (area - rod_area) * 0.1,
        "mount_low": lo, "mount_high": hi, "mount_distance_low": math.hypot(*lo), "mount_distance_high": math.hypot(*hi),
    }


def describe(p: CylinderParams) -> str:
    i = info(p)
    shape = f"curved (radius {p.radius_of_curvature:g} mm)" if curved(p) else "straight"
    stroke = f"{i['stroke']:.1f} mm"
    if i["stroke_angle"] is not None:
        stroke += f" ({i['stroke_angle']:.1f}°)"
    return (
        f"{shape.capitalize()} cylinder, bore ⌀{i['bore']:.2f} mm, outer ⌀{i['cylinder_diameter']:.2f} mm, "
        f"{i['total_height']:.1f} mm high (flange {i['flange_size']:g} mm square). "
        f"Stroke {stroke}, {i['efficiency'] * 100:.0f}% of the height. "
        f"Force per bar: {i['push_force_per_bar']:.1f} N out, {i['pull_force_per_bar']:.1f} N in. "
        f"Mounting holes {i['mount_distance_low']:.1f} to {i['mount_distance_high']:.1f} mm apart."
    )


def from_json(data: dict, base: CylinderParams | None = None) -> CylinderParams:
    """Parameters from an OpenSCAD-style JSON struct (keys as in CylinderParams; others ignored)."""
    names = {f.name for f in fields(CylinderParams)}
    return replace(base or CylinderParams(), **{k: v for k, v in data.items() if k in names})


def main() -> None:
    ap = argparse.ArgumentParser(description="Pneumatic cylinder with X-ring seals (STEP)")
    ap.add_argument("--json", help="JSON file with a 'cylinder' struct (as for the OpenSCAD model)")
    ap.add_argument("--height", type=float, help="cylinder height along its axis (mm)")
    ap.add_argument("--radius", type=float, help="radius of curvature (mm), 0 = straight")
    ap.add_argument("--assembly", action="store_true", help="write the assembled cylinder instead of the print layout")
    ap.add_argument("--out", default="pneumatic_cylinder.step")
    a = ap.parse_args()
    p = CylinderParams()
    if a.json:
        with open(a.json) as fh:
            data = json.load(fh)
        p = from_json(data.get("cylinder", data), p)
    if a.height is not None:
        p = replace(p, cylinder_height=a.height)
    if a.radius is not None:
        p = replace(p, radius_of_curvature=a.radius)
    export_step(build_assembly(p) if a.assembly else build_print_layout(p), a.out)
    print(f"Wrote {a.out}: {describe(p)}")


if __name__ == "__main__":
    main()
