"""Printed helpers for making the steel parts with a hacksaw, a drill and a file.

Each jig is a 5 mm sheet that lies on the bar, pushed against one edge of it by a lip, so the
bar's own width (which varies by a millimetre) does not matter.  The small holes take a 3 mm
(1/8") drill or a centre punch: mark through them, take the jig off, then drill to size.
All of them print flat, lips up, without supports.

Frame of every jig, as printed: the sheet on the bed, x across the bar (0 at the edge the lip
hooks over), y along the bar.
"""

from __future__ import annotations

import dataclasses

from cad_build.geom import box, cached_part, cyl_z, prism_xy

from . import encoder as N
from . import layout as LY
from .params import Params

SHEET = 5.0           # thickness: enough to keep a 3 mm drill upright
LIP = 4.0             # thickness of a lip
LIP_HEIGHT = 5.0
GUIDE = 3.4           # guide holes
NOTCH = 3.0           # depth of the V marks on an edge
GO, NO_GO = 0.0, 0.5  # the slot gauge's tongues: the axle flats plus this much


def _key(p: Params):
    return repr(dataclasses.asdict(p))


def _vee(x_edge: float, y: float, inward: float):
    """A V cut into the edge at x_edge, pointing ``inward`` (signed) into the sheet."""
    return prism_xy([(x_edge - 0.01 * inward, y - NOTCH), (x_edge + inward, y), (x_edge - 0.01 * inward, y + NOTCH)], -1.0, SHEET + 1.0)


@cached_part(_key)
def jig_plate(p: Params):
    """Marks a side plate on the end of the flat bar: the slot, its end hole, the bolt and keeper holes.

    The row of three holes level with the V in the free edge is for the encoder drive: drill
    those only in the plate away from the drum, and only if you fit one.

    y = 0 is the top end of the plate (two stops rest on the end of the bar); the far end of the
    jig is where the plate is sawn off.
    """
    L, k = LY.layout(p), p.cradle
    w, h, s = k.plate_width, L.plate_height, L.slot_width
    top = SHEET + LIP_HEIGHT
    part = box(-LIP, w, -LIP, h, 0.0, SHEET)
    part += box(-LIP, 0.0, -LIP, h, SHEET, top)                                  # lip along the edge
    part += box(0.0, w / 2 - s / 2 - 6.0, -LIP, 0.0, SHEET, top)                 # stops on the end, either side of the slot
    part += box(w / 2 + s / 2 + 6.0, w, -LIP, 0.0, SHEET, top)
    slot_end = h - L.slot_hole_z                                                 # from the top end to the middle of the end hole
    cuts = [box(w / 2 - s / 2, w / 2 + s / 2, -LIP - 1.0, slot_end - s / 2 - 3.5, -1.0, top + 1.0)]   # window to scribe the slot's sides
    cuts += [cyl_z(GUIDE / 2, -1.0, SHEET + 1.0, w / 2, slot_end)]
    cuts += [cyl_z(GUIDE / 2, -1.0, SHEET + 1.0, w / 2 + sx * k.joint_spacing / 2, h - k.joint_height) for sx in (-1, 1)]
    cuts += [cyl_z(GUIDE / 2, -1.0, SHEET + 1.0, w / 2 + L.keeper_x, h - L.keeper_z)]
    extra = N.plate_holes(p)
    cuts += [cyl_z(GUIDE / 2, -1.0, SHEET + 1.0, w / 2 + x, h - z) for x, z, _, _ in extra]
    cuts += [_vee(w, h - extra[0][1], -NOTCH)]
    return part - cuts


@cached_part(_key)
def jig_foot(p: Params):
    """Marks the four holes in the flat leg of a foot, two from each end, and where the plate goes.

    It is as long as the foot is from its end to the edge of the side plate.  Lay it on the
    outside of the leg with the lip over the heel and one end flush with the end of the foot:
    its two holes are two of the four, and its other end is the line the plate's edge goes on.
    Then do the same from the other end of the foot.
    """
    k = p.cradle
    near = k.foot_length / 2 - k.base_bolt_x_outer
    n = k.foot_length / 2 - k.plate_width / 2
    part = box(-LIP, k.foot_leg, 0.0, n, 0.0, SHEET) + box(-LIP, 0.0, 0.0, n, SHEET, SHEET + LIP_HEIGHT)
    return part - [cyl_z(GUIDE / 2, -1.0, SHEET + 1.0, k.base_bolt_offset, y) for y in (near, n - near)]


@cached_part(_key)
def jig_bar(p: Params):
    """Marks the two clamp-bolt holes in a rail or a back bar; it is as long as a back bar.

    On a back bar its ends are flush with the bar's.  On a rail the V mark in its middle goes on
    the line where the middle of the upright will be.
    """
    L, k = LY.layout(p), p.cradle
    w, n = k.plate_width, L.back_bar_length
    part = box(-LIP, w, 0.0, n, 0.0, SHEET) + box(-LIP, 0.0, 0.0, n, SHEET, SHEET + LIP_HEIGHT)
    half = (L.clamp_y1 - L.clamp_y0) / 2
    cuts = [cyl_z(GUIDE / 2, -1.0, SHEET + 1.0, w / 2, n / 2 + s * half) for s in (-1, 1)]
    cuts += [_vee(w, n / 2, -NOTCH)]
    return part - cuts


@cached_part(_key)
def gauge_slot(p: Params):
    """Go / no-go gauge for the slots: the long tongue must slide in, the short one must not."""
    f = p.motor.axle_flats
    body = box(-11.0, 11.0, -9.0, 9.0, 0.0, SHEET)
    go = box(-(f + GO) / 2, (f + GO) / 2, 9.0, 34.0, 0.0, SHEET)
    no = box(-(f + NO_GO) / 2, (f + NO_GO) / 2, -24.0, -9.0, 0.0, SHEET)
    return body + go + no


JIGS = {"jig_plate": jig_plate, "jig_foot": jig_foot, "jig_bar": jig_bar, "gauge_slot": gauge_slot}
NOTES = {
    "jig_plate": "side plates: slot, end hole, bolt holes, keeper hole, the length, and the three holes for the encoder",
    "jig_foot": "feet: the holes in the flat leg, and where the plate goes",
    "jig_bar": "rack rails and back bars: the clamp-bolt holes",
    "gauge_slot": "slot width: long tongue in, short tongue not",
}
