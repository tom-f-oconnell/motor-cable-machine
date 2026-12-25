"""The cradle: two side plates with a slot for the axle flats, each bolted to a foot of steel angle.

Both plates are the same part, and so are both feet.  The plate is a piece of flat bar with a
slot sawn down to a drilled hole; the foot is a piece of angle with six holes.  The same feet
are screwed to a wooden floor or bolted to the rails of the rack clamp (rack.py).
"""

from __future__ import annotations

import dataclasses

from build123d import Align, Circle, Polygon, Pos, Rectangle
from cad_build.geom import arc_pts, cached_part, cyl_y, cyl_z, prism_yz, sketch_xz

from . import layout as LY
from .params import Params

CORNER = 6.0          # top corners of a plate, cut off
MOUTH = 2.0           # lead-in at the mouth of the slot
FILLET = 6.0          # inside corner of rolled angle


def _key(p: Params):
    return repr(dataclasses.asdict(p))


def plate_sketch(p: Params):
    """Outline of a side plate, x across (0 at the middle) and y up from the base."""
    L, k = LY.layout(p), p.cradle
    w, h, s = k.plate_width, L.plate_height, L.slot_width
    sk = Rectangle(w, h, align=(Align.CENTER, Align.MIN))
    sk -= Pos(0, (h + L.slot_hole_z) / 2 + 0.5) * Rectangle(s, h - L.slot_hole_z + 1.0)
    sk -= Pos(0, L.slot_hole_z) * Circle(s / 2)
    for sx in (-1, 1):
        sk -= Polygon((sx * w / 2, h), (sx * (w / 2 - CORNER), h), (sx * w / 2, h - CORNER), align=None)
        sk -= Polygon((sx * s / 2, h), (sx * (s / 2 + MOUTH), h), (sx * s / 2, h - MOUTH), align=None)
        sk -= Pos(sx * k.joint_spacing / 2, k.joint_height) * Circle(LY.JOINT_HOLE / 2)
    sk -= Pos(L.keeper_x, L.keeper_z) * Circle(LY.KEEPER_TAP_DRILL / 2)
    return sk


@cached_part(_key)
def side_plate(p: Params):
    """A side plate with its inner face at y = 0 and its outer face at y = thickness."""
    return sketch_xz(plate_sketch(p), 0.0, p.cradle.plate_thickness)


def plate_features(p: Params) -> list[str]:
    """Where everything is on a side plate, measured the way it is marked out."""
    L, k = LY.layout(p), p.cradle
    w, h = k.plate_width, L.plate_height
    return [
        f"Flat bar {k.plate_thickness:g} x {w:g} mm, {h:g} mm long.  The top end is the end with the slot.",
        f"Slot: {L.slot_width:g} mm wide, in the middle of the width, from the top end down to a {L.slot_width:g} mm hole whose "
        f"middle is {h - L.slot_hole_z:.1f} mm from the top end.  The axle centre ends up {h - L.axle_height:g} mm from the top end, "
        f"{L.axle_height:g} mm from the bottom.",
        f"Two {LY.JOINT_HOLE:g} mm holes (M8 or 5/16\"), {k.joint_height:g} mm from the bottom end, {w / 2 - k.joint_spacing / 2:.1f} mm from "
        f"each long edge ({k.joint_spacing:g} mm apart).",
        f"Keeper: one {LY.KEEPER_TAP_DRILL:g} mm hole tapped M6, {h - L.keeper_z:.1f} mm from the top end and {L.keeper_x:.1f} mm to one side of "
        "the middle of the slot.",
        f"Top corners cut off {CORNER:g} mm, the mouth of the slot eased {MOUTH:g} mm.",
    ]


@cached_part(_key)
def foot(p: Params, side: int = 1):
    """A foot with its heel (outside corner) on the x axis and its flat leg towards ``side`` * y."""
    k = p.cradle
    leg, t, n = k.foot_leg, k.foot_thickness, k.foot_length
    section = [(0.0, 0.0), (leg, 0.0), (leg, t)] + arc_pts(t + FILLET, t + FILLET, FILLET, -90.0, -180.0, 9) + [(t, leg), (0.0, leg)]
    if side < 0:
        section = [(-y, z) for y, z in reversed(section)]
    part = prism_yz(section, -n / 2, n / 2)
    holes = [cyl_y(LY.JOINT_HOLE / 2, min(0.0, side * t) - 1.0, max(0.0, side * t) + 1.0, sx * k.joint_spacing / 2, k.joint_height) for sx in (-1, 1)]
    holes += [cyl_z(LY.BASE_HOLE / 2, -1.0, t + 1.0, x, side * k.base_bolt_offset) for x in base_bolt_xs(p)]
    return part - holes


def base_bolt_xs(p: Params) -> tuple[float, ...]:
    """Where the four holes of a foot's flat leg are along it, from its middle."""
    outer, inner = p.cradle.base_bolt_x_outer, LY.layout(p).base_x_inner
    return (-outer, -inner, inner, outer)


def foot_features(p: Params) -> list[str]:
    k = p.cradle
    n = k.foot_length
    return [
        f"Angle {k.foot_leg:g} x {k.foot_leg:g} x {k.foot_thickness:g} mm, {n:g} mm long.",
        f"Flat leg (on the floor): four {LY.BASE_HOLE:g} mm holes (M10 or 3/8\"), {k.base_bolt_offset:g} mm from the heel, at "
        f"{n / 2 - k.base_bolt_x_outer:g} and {n / 2 - LY.layout(p).base_x_inner:g} mm from each end.",
        f"Upright leg: two {LY.JOINT_HOLE:g} mm holes, {k.joint_height:g} mm above the bottom, {k.joint_spacing:g} mm apart about the "
        f"middle of the length.  Drill them through the side plate, clamped on with its edges {n / 2 - k.plate_width / 2:.1f} mm from the ends "
        "(the length of jig_foot).",
    ]
