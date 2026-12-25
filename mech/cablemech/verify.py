"""Run every check on one parameter set and report the results.

They cover what a parametric model gets wrong when a number changes: a drum too long for the axle,
parts that pass through each other, holes too near an edge, meshes a slicer would reject, and a
load that has outgrown a part.  They do not show that the machine is safe: nothing here has been
built or measured.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from cad_build import checks

from . import assembly as A
from . import drawings, loads, plates, rack
from . import layout as LY
from .params import Params


@dataclass
class Result:
    name: str
    ok: bool
    detail: str

    def line(self) -> str:
        return f"{'PASS' if self.ok else 'FAIL'}  {self.name}: {self.detail}"


#: Pairs that are meant to share space or to touch along a line: threads in tapped holes, the cord in its groove.
THREADED = (("keeper_drum", "side_plate_drum"), ("keeper_other", "side_plate_other"), ("drum", "cord_run"))


def web(bolt: float, hole: float) -> float:
    """Least steel between a hole and an edge: the hole's middle 1.5 bolt diameters in."""
    return 1.5 * bolt - hole / 2
MARGIN_MIN = 1.15           # every load must be inside its limit by at least this
FLEET_MAX = 2.0             # degrees


def _fmt(pairs) -> str:
    return ", ".join(f"{a} x {b} = {v:.1f} mm3" for a, b, v in pairs) or "none"


def check_fit(p: Params) -> list[Result]:
    """Does the drum, with its spacers, the plate and the nut, fit on the axle?"""
    L, k = LY.layout(p), p.cradle
    need = k.nut_engagement_min
    out = []
    longest = LY.longest_travel(p)
    out.append(Result(
        "axle length, drum side", L.nut_engagement_drum >= need - 1e-6,
        f"{L.nut_engagement_drum:.1f} mm of thread left for the nut (needs {need:g}): shoulder to axle end {LY.room(p):.1f} mm, drum "
        f"{L.drum_length:.1f} mm, {L.spacer_washers} spacer washers ({L.spacer:g} mm), plate, washer; the longest travel that fits is "
        f"{longest:.0f} mm",
    ))
    out.append(Result("axle length, other side", L.nut_engagement_other >= need - 1e-6,
                      f"{L.nut_engagement_other:.1f} mm of thread left for the nut (needs {need:g})"))
    out.append(Result("drum to frame plate", L.gap_plate >= p.drum.gap_plate - 1e-6, f"{L.gap_plate:.2f} mm gap (at least {p.drum.gap_plate:g})"))
    slack = (p.drum.bore - max(k.axle_washer_diameter, p.motor.locknut_diameter)) / 2
    out.append(Result("bore over the spacers", slack >= 1.0, f"{slack:.1f} mm all round the widest thing on the axle"))
    head = L.cbore_depth - LY.M5_HEAD_HEIGHT
    out.append(Result("drum screws", head >= 0.5 and L.bolt_engagement <= p.adapter.thickness - 1.0,
                      f"M5 x {L.bolt_length:g}: heads {head:.1f} mm below the end face, {L.bolt_engagement:g} mm of thread in a {p.adapter.thickness:g} mm adapter"))
    return out


def check_parts(p: Params) -> list[Result]:
    out = []
    for name in A.QUANTITY:
        shape = A.part(p, name)
        problems = checks.solid_problems(shape)
        detail = f"one body, {shape.volume / 1000:.1f} cm3"
        if name in A.PRINTED or name == "drum":
            mesh = checks.mesh_report(shape, 0.02 if name == "drum" else 0.01)
            if not mesh.watertight:
                problems.append(f"mesh has {mesh.open_edges} open and {mesh.non_manifold_edges} non-manifold edges")
            if abs(mesh.volume - shape.volume) > 0.01 * shape.volume:
                problems.append("mesh volume differs from solid volume")
            detail += f", watertight mesh of {mesh.triangles} triangles"
        out.append(Result(f"solid {name}", not problems, "; ".join(problems) or detail))
    for name in A.PRINTED:
        shape = A.part(p, name)
        oh = checks.overhangs(shape)
        bb = shape.bounding_box()
        fits = max(bb.size.X, bb.size.Y) <= max(p.printer.bed_x, p.printer.bed_y) - 10 and min(bb.size.X, bb.size.Y) <= min(p.printer.bed_x, p.printer.bed_y) - 10
        ok = oh.steep_area <= 5.0 and oh.bridge_span <= 1.0 and fits
        out.append(Result(f"printable {name}", ok, f"{bb.size.X:.0f} x {bb.size.Y:.0f} x {bb.size.Z:.0f} mm, {oh.bed_area:.0f} mm2 on the bed, "
                          f"{oh.steep_area:.0f} mm2 of overhang, longest bridge {oh.bridge_span:.0f} mm"))
    try:
        pls = plates.plates(p)
        out.append(Result("print plates", True, ", ".join(f"{pl.stem}: {len(pl.slots)} parts" for pl in pls)))
    except ValueError as err:
        out.append(Result("print plates", False, str(err)))
    return out


def check_flat(p: Params) -> list[Result]:
    """Holes of the flat steel parts: far enough from the edges and from each other."""
    out = []
    k = p.cradle
    need_base = web(k.base_bolt, LY.BASE_HOLE)
    for f in (rack.rail(p), rack.back_bar(p)):
        problems = f.problems(web=need_base)
        out.append(Result(f"holes {f.name}", not problems, "; ".join(problems) or f"{len(f.holes)} holes, each at least {need_base:.1f} mm from an edge"))
    dist = drawings.plate_edge_distances(p)
    need = {"bolt hole to the side edge": web(k.joint_bolt, LY.JOINT_HOLE), "bolt hole to the bottom edge": web(k.joint_bolt, LY.JOINT_HOLE),
            "keeper hole to the slot": 3.0, "keeper hole to the top edge": 4.0, "slot to the side edge": 20.0}
    bad = [f"{k} {v:.1f} mm (needs {need[k]:.1f})" for k, v in dist.items() if v < need[k] - 1e-6]
    out.append(Result("holes side_plate", not bad, "; ".join(bad) or ", ".join(f"{k} {v:.1f} mm" for k, v in dist.items())))
    L = LY.layout(p)
    # keeper: its washer must stand in the way of the washer under the axle nut
    gap = math.hypot(L.keeper_x, L.keeper_z - L.axle_height) - k.axle_washer_diameter / 2 - LY.KEEPER_HEAD / 2
    out.append(Result("keeper screw", 0.0 < gap <= 1.5, f"its washer is {gap:.1f} mm from the washer under the axle nut"))
    # clamp bolts: room for a washer and a socket beside the side plates
    room = min(L.y_plate_drum - L.clamp_y1, L.clamp_y0 - L.y_plate_other) - k.base_bolt
    out.append(Result("clamp bolts beside the plates", room >= 3.0, f"{room:.1f} mm between a clamp bolt's washer and the nearest side plate"))
    return out


def _clean(parts):
    return [q for q in parts if q.name != "cord_wound"]


def check_interference(p: Params) -> list[Result]:
    out = []
    floor = _clean(A.floor_group(p))
    wood = tuple((q.name, "floor") for q in floor if q.name.startswith("floor_screw"))
    hits = checks.interferences(floor, tolerance=0.05, skip=THREADED + wood)
    out.append(Result("nothing overlaps, on the floor", not hits, f"{len(floor)} parts; overlaps: {_fmt(hits)}"))
    # the rack clamp adds its own parts; the cradle and drive were checked above
    racked = _clean(A.rack_group(p))
    own = [q for q in racked if q.name.startswith(("rack_", "clamp_", "foot_bolt", "foot_nut", "upright"))]
    rest = [q for q in racked if q not in own and q.name not in ("motor", "axle", "adapter", "drum") and not q.name.startswith(("drum_screw", "spacer"))]
    hits = checks.interferences(own, tolerance=0.05) + checks.cross_interferences(own, rest, tolerance=0.05)
    hits += checks.cross_interferences([q for q in own if q.name.startswith("clamp_")], [q for q in racked if q.name in ("motor", "drum")], tolerance=0.05)
    out.append(Result("nothing overlaps, on the rack", not hits, f"{len(own)} clamp parts against {len(rest)} others; overlaps: {_fmt(hits)}"))
    return out


def check_clearances(p: Params) -> list[Result]:
    L, k, m, d = LY.layout(p), p.cradle, p.motor, p.drum
    out = []
    shell = L.axle_height - m.shell_diameter / 2
    out.append(Result("motor above the base", shell >= 8.0, f"{shell:.1f} mm under the shell"))
    side = min(L.y_plate_drum, -L.y_plate_other) - m.shell_width / 2
    out.append(Result("motor between the plates", side >= 10.0, f"{side:.1f} mm from the rim of the shell to the nearer plate"))
    cord = L.cord_height - p.cord.diameter / 2
    out.append(Result("cord above the base", cord >= 15.0, f"{cord:.1f} mm under the cord where it leaves the drum"))
    near = L.y_plate_drum - (L.y_cord_first + p.cord.diameter / 2)
    out.append(Result("cord beside the drum-side plate", near >= 3.0, f"{near:.1f} mm between the outermost wrap and the plate"))
    f = loads.loads(p, L)
    out.append(Result("fleet angle", f.fleet_angle <= FLEET_MAX, f"{f.fleet_angle:.2f} degrees either side with the guide {p.floor.guide_distance:g} mm away (at most {FLEET_MAX:g})"))
    top = L.plate_height - L.axle_height - k.axle_washer_diameter / 2
    out.append(Result("plate above the axle washer", top >= 8.0, f"{top:.1f} mm of plate above the washer under the axle nut"))
    land = d.pitch - 2 * (d.groove_radius**2 - (d.groove_radius - d.groove_depth) ** 2) ** 0.5
    out.append(Result("land between grooves", land >= 0.3, f"{land:.2f} mm"))
    return out


def check_loads(p: Params) -> list[Result]:
    out = []
    for g in loads.margins(p):
        out.append(Result(f"load: {g.what}", g.factor >= MARGIN_MIN, f"{g.value:.0f} {g.unit} against {g.limit:.0f} {g.unit} ({g.factor:.1f} times){', ' + g.note if g.note else ''}"))
    return out


def check_drawings(p: Params, folder) -> list[Result]:
    """Read the DXF files back: right size, in millimetres, and the right number of holes."""
    out = []
    expect = {"side_plate": 3, "rack_rail": 4, "rack_back_bar": 2}
    for name, (sk, _, _, _) in drawings.sketches(p).items():
        got = drawings.read_back(folder / f"{name}.dxf")
        bb = sk.bounding_box()
        ok = abs(got["size"][0] - bb.size.X) < 0.01 and abs(got["size"][1] - bb.size.Y) < 0.01 and got["units"] == 4 and got["kinds"].get("CIRCLE", 0) == expect[name]
        out.append(Result(f"drawing {name}.dxf", ok, f"{got['size'][0]:.2f} x {got['size'][1]:.2f} mm, {got['kinds']}"))
    return out


def run(p: Params, drawings_folder=None, log=None) -> list[Result]:
    results = []
    steps = [check_fit, check_parts, check_flat, check_clearances, check_loads, check_interference]
    for step in steps:
        got = step(p)
        results += got
        if log:
            for r in got:
                log(r.line())
    if drawings_folder is not None:
        got = check_drawings(p, drawings_folder)
        results += got
        if log:
            for r in got:
                log(r.line())
    return results
