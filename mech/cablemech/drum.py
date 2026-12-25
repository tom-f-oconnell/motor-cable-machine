"""The cord drum: a grooved barrel with two flanges that bolts to a threaded disc adapter.

Modelled in its own frame: z along the axis, 0 at the end that faces the motor, the bolt holes
at 0, 60, ... degrees and the cord anchor at 30.  One part to turn and mill from a 4" (101.6 mm)
round bar, or to print in nylon.

    motor end                                              outer end
    ring around the adapter | flange | groove ... groove | flange
    recess for the adapter, then a relief for the end of the motor's thread, then the bore

Six M5 socket head screws go in from the outer end, through the drum, into the adapter.  Their
heads sit in counterbores, and so does the M6 button head that holds the cord's spliced eye:
nothing stands proud of the outer end, which runs a couple of millimetres from the frame plate.
"""

from __future__ import annotations

import dataclasses
import math

from build123d import Circle, Helix, Plane, Pos, Rot, Sphere, sweep
from cad_build.geom import cached_part, cyl_z, revolve_rz

from . import layout as LY
from .params import Params

ANCHOR_ANGLE = 30.0          # degrees: half way between two screws
EDGE_BREAK = 0.5             # chamfer on the outer corners


def _key(p: Params):
    return repr(dataclasses.asdict(p))


def groove_path(p: Params, L: LY.Layout, radius: float):
    """Helix along the groove at ``radius`` from the axis, from the wrap nearest the motor to the anchor.

    Right-handed about +z: with the drum on the right-hand side of the motor and the cord leaving
    towards +x on the side nearest the base, pulling the cord turns the drum clockwise as seen from
    its outer end.
    """
    turn = ANCHOR_ANGLE - 360.0 * L.wraps
    return Rot(0, 0, turn) * (Pos(0, 0, L.z_groove_last) * Helix(p.drum.pitch, L.helix_length, radius))


def _polar(r: float, deg: float) -> tuple[float, float]:
    return r * math.cos(math.radians(deg)), r * math.sin(math.radians(deg))


@cached_part(_key)
def drum(p: Params):
    L, d = LY.layout(p), p.drum
    n = L.drum_length
    r_bore, r_fl, r_cr = d.bore / 2, d.flange_diameter / 2, L.crest_radius
    r_rec, r_rel = L.recess_diameter / 2, L.relief_diameter / 2
    z_rec, z_rel, ft, e = L.recess_depth, L.recess_depth + L.relief_depth, d.flange_thickness, EDGE_BREAK
    profile = [
        (r_bore, z_rel), (r_bore, n - e), (r_bore + e, n),                       # bore, outer end
        (r_fl - e, n), (r_fl, n - e), (r_fl, n - ft), (r_cr, n - ft),            # outer flange
        (r_cr, ft), (r_fl, ft), (r_fl, e), (r_fl - e, 0.0),                      # barrel, inner flange
        (r_rec + e, 0.0), (r_rec, e), (r_rec, z_rec), (r_rel, z_rec), (r_rel, z_rel),   # recess, relief
    ]
    body = revolve_rz(profile)

    # the groove: a round-nosed cut along a helix, run out in a ball at each end
    path = groove_path(p, L, L.root_radius + d.groove_radius)
    cut = sweep(Plane(origin=path @ 0, z_dir=path % 0) * Circle(d.groove_radius), path, is_frenet=True)
    cut = cut + Pos(*(path @ 0)) * Sphere(d.groove_radius) + Pos(*(path @ 1)) * Sphere(d.groove_radius)
    body = body - cut

    holes = []
    for i in range(6):
        x, y = _polar(p.adapter.bolt_circle / 2, 60.0 * i)
        holes.append(cyl_z(LY.M5_CLEARANCE / 2, z_rec - 1.0, n + 1.0, x, y))
        holes.append(cyl_z(LY.M5_CBORE / 2, n - L.cbore_depth, n + 1.0, x, y))
    ax, ay = _polar(L.anchor_radius, ANCHOR_ANGLE)
    floor = n - L.anchor_pocket_depth
    holes.append(cyl_z(LY.ANCHOR_POCKET / 2, floor, n + 1.0, ax, ay))
    holes.append(cyl_z(LY.ANCHOR_TAP_DRILL / 2, floor - LY.ANCHOR_THREAD_DEPTH, floor + 0.5, ax, ay))
    return body - holes


def anchor_point(p: Params) -> tuple[float, float, float]:
    """Middle of the floor of the cord pocket, in the drum's frame."""
    L = LY.layout(p)
    x, y = _polar(L.anchor_radius, ANCHOR_ANGLE)
    return x, y, L.drum_length - L.anchor_pocket_depth


def cord_on_drum(p: Params, wraps: float | None = None):
    """The wound cord, for the pictures: ``wraps`` turns counted back from the anchor (default: all)."""
    L = LY.layout(p)
    wraps = L.wraps if wraps is None else min(wraps, L.wraps)
    turn = ANCHOR_ANGLE - 360.0 * wraps
    z0 = L.z_groove_first - wraps * p.drum.pitch
    path = Rot(0, 0, turn) * (Pos(0, 0, z0) * Helix(p.drum.pitch, wraps * p.drum.pitch, L.pitch_radius))
    return sweep(Plane(origin=path @ 0, z_dir=path % 0) * Circle(p.cord.diameter / 2), path, is_frenet=True), path @ 0, path % 0


def mass(p: Params, density: float = 2.70) -> float:
    """Mass in grams (default: aluminium)."""
    return drum(p).volume / 1000.0 * density


def facts(p: Params) -> list[str]:
    """What a machinist or a print service needs to know, for the report."""
    L, d = LY.layout(p), p.drum
    wall = p.adapter.bolt_circle / 2 - LY.M5_CBORE / 2 - d.bore / 2
    return [
        f"Overall: {d.flange_diameter:g} mm across the flanges, {L.drum_length:.2f} mm long, bore {d.bore:g} mm.  "
        f"Volume {drum(p).volume / 1000:.0f} cm3: {mass(p):.0f} g in aluminium, {mass(p, 1.01):.0f} g in PA12.",
        f"Groove: {d.groove_radius:g} mm radius, {d.groove_depth:g} mm deep, on a {d.root_diameter:g} mm root diameter, right-hand helix of "
        f"{d.pitch:g} mm pitch, {L.wraps:.2f} turns ({p.cord.dead_wraps:g} dead wraps and {p.cord.travel:g} mm of cord at "
        f"{L.travel_per_wrap:.1f} mm a turn).  It ends in the anchor pocket at the outer end.",
        f"Motor end: recess {L.recess_diameter:g} mm x {L.recess_depth:g} mm deep for the adapter (its floor is the mounting face: flat and "
        f"square to the bore), then a relief {L.relief_diameter:.1f} mm x {L.relief_depth:g} mm deep for the end of the motor's thread.",
        f"Six holes {LY.M5_CLEARANCE:g} mm on a {p.adapter.bolt_circle:g} mm circle, right through, counterbored {LY.M5_CBORE:g} mm x "
        f"{L.cbore_depth:.1f} mm deep from the outer end for M5 x {L.bolt_length:g} socket head cap screws "
        f"({L.bolt_engagement:g} mm of thread in the adapter).  The wall between a counterbore and the bore is {wall:.1f} mm.",
        f"Cord anchor at {ANCHOR_ANGLE:g} degrees from a screw hole: pocket {LY.ANCHOR_POCKET:g} mm x {L.anchor_pocket_depth:g} mm deep at "
        f"{L.anchor_radius:g} mm from the axis (it breaks out into the last turn of the groove), with an M6 thread "
        f"{LY.ANCHOR_THREAD_DEPTH:g} mm deep in its floor (modelled as its {LY.ANCHOR_TAP_DRILL:g} mm tap drill).",
        f"Tolerances: +/-0.1 mm will do everywhere.  Break all edges {EDGE_BREAK:g} mm; the groove wants a smooth finish (Ra 1.6 or better), "
        "because the cord slides sideways in it under load.",
    ]
