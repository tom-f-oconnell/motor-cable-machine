"""Clamp that holds the cradle on the upright of a squat rack.

Two rails lie across the face of the upright under the cradle's feet.  Behind the upright each
has a back bar, and two bolts beside the tube pull the pair together.  Nothing goes through the
rack's holes, so their size and spacing do not matter.  Rails and back bars are the same flat
bar as the side plates; a printed pad (or a piece of inner tube) keeps each off the paint.

On the rack the frame of layout.py is turned: x runs up the upright and z points away from the
face the cradle sits on.
"""

from __future__ import annotations

import dataclasses

from cad_build.flat import Flat
from cad_build.geom import box, cached_part

from . import layout as LY
from .params import Params

PAD_LIP = 2.0         # thickness of the lips that keep a pad on its bar
PAD_LIP_HEIGHT = 4.0
PAD_SLACK = 1.2       # the bar is rolled, not ground: its width varies by a millimetre


def _key(p: Params):
    return repr(dataclasses.asdict(p))


def rail(p: Params, end: int = 1) -> Flat:
    """The rail under the +x (``end`` = 1) or -x ends of the feet."""
    L, k = LY.layout(p), p.cradle
    x, w, t = end * k.base_bolt_x_outer, k.plate_width, k.plate_thickness
    holes = [(x, y, LY.BASE_HOLE) for y in (L.y_base_other, L.clamp_y0, L.clamp_y1, L.y_base_drum)]
    return Flat("rack_rail", x - w / 2, x + w / 2, L.rail_y0, L.rail_y1, t, -t, holes,
                note=f"{t:g} x {w:g} mm flat bar")


def back_bar(p: Params, end: int = 1) -> Flat:
    L, k, r = LY.layout(p), p.cradle, p.rack
    x, w, t = end * k.base_bolt_x_outer, k.plate_width, k.plate_thickness
    z = L.z_tube - r.tube_depth - r.pad_thickness - t
    half = L.back_bar_length / 2
    return Flat("rack_back_bar", x - w / 2, x + w / 2, r.offset - half, r.offset + half, t, z,
                [(x, L.clamp_y0, LY.BASE_HOLE), (x, L.clamp_y1, LY.BASE_HOLE)], note=f"{t:g} x {w:g} mm flat bar")


@cached_part(_key)
def pad(p: Params):
    """A pad lying on the bed: the sheet, with a lip along each long edge of the bar it sits on.

    x along the upright (the width of the bar), y across the upright.
    """
    k, r = p.cradle, p.rack
    half = k.plate_width / 2 + PAD_SLACK / 2
    sheet = box(-half - PAD_LIP, half + PAD_LIP, -r.tube_width / 2, r.tube_width / 2, 0.0, r.pad_thickness)
    top = r.pad_thickness + PAD_LIP_HEIGHT
    y0, y1 = -r.tube_width / 2, r.tube_width / 2
    lips = [box(-half - PAD_LIP, -half, y0, y1, r.pad_thickness, top), box(half, half + PAD_LIP, y0, y1, r.pad_thickness, top)]
    return sheet + lips


def rail_features(p: Params) -> list[str]:
    L, k = LY.layout(p), p.cradle
    y0 = L.rail_y0
    pos = ", ".join(f"{y - y0:.1f}" for y in (L.y_base_other, L.clamp_y0, L.clamp_y1, L.y_base_drum))
    return [
        f"Flat bar {k.plate_thickness:g} x {k.plate_width:g} mm, {L.rail_length:g} mm long.",
        f"Four {LY.BASE_HOLE:g} mm holes along the middle of the width, at {pos} mm from the end that goes on the side away from the drum.  "
        f"The two middle ones ({L.clamp_y1 - L.clamp_y0:.1f} mm apart) take the clamp bolts beside the upright; the outer two take the bolts "
        "through the feet, and are best marked through the feet with the motor in place.",
    ]


def back_bar_features(p: Params) -> list[str]:
    L, k = LY.layout(p), p.cradle
    return [
        f"Flat bar {k.plate_thickness:g} x {k.plate_width:g} mm, {L.back_bar_length:g} mm long.",
        f"Two {LY.BASE_HOLE:g} mm holes along the middle of the width, {L.clamp_y1 - L.clamp_y0:.1f} mm apart, the same distance from each end.",
    ]
