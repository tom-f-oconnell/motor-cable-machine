"""Run every check on one parameter set and report the results.

They cover what a parametric model gets wrong when a number changes: a drum too long for the axle,
parts that pass through each other, holes too near an edge, meshes a slicer would reject, and a
load that has outgrown a part; for the electronics enclosure, a controller that does not fit its
bay, a screw too long for the supply, plastic too near the brake resistor; for the encoder drive, a hub with less room
beside it than the pulleys need.  They do not show that
the machine is safe: nothing here has been built or measured.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from cad_build import checks

from . import assembly as A
from . import drawings, loads, plates, rack
from . import enclosure as E
from . import encoder as N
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


def check_enclosure(p: Params) -> list[Result]:
    """The electronics enclosure: does everything fit, stay cool enough and stay clear of the rest?"""
    P, e, s, c, r, b = E.plan(p), p.enclosure, p.supply, p.controller, p.resistor, p.board
    t = e.plate_thickness
    out = []

    # the controller as set, and the ones the box is known to take
    problems = E.controller_fit(p, (c.length, c.width, c.height))
    fits = [n for n, size in E.CONTROLLERS.items() if not E.controller_fit(p, size)]
    out.append(Result("enclosure: controller in its bay", not problems,
                      "; ".join(problems) or f"{c.length:g} x {c.width:g} x {c.height:g} mm as set; of the known ones it takes: {', '.join(fits) or 'none'}"))

    # height under the cover
    tall = {
        "supply": (s.height, 4.0),                                   # the fan needs air above it
        "studs over the controller": (P.stud_length - t, 2.0),
        "capacitors on the clamp board": (P.board_z + b.thickness + b.tallest, 2.0),
        "thermostat with its receptacles": (E.THERMOSTAT[2] + 8.0 + 12.0, 2.0),
        "bridge with its receptacles": (E.BRIDGE[1] + 8.0 + 14.0, 2.0),
        "brake resistor": (r.height, e.resistor_gap),
    }
    low = [f"{k} {e.height - h:.1f} mm (needs {need:g})" for k, (h, need) in tall.items() if e.height - h < need - 1e-6]
    out.append(Result("enclosure: height under the cover", not low,
                      "; ".join(low) or ", ".join(f"{k} {e.height - h:.1f} mm to spare" for k, (h, _) in tall.items())))

    # screws into the supply's base
    depth = P.supply_screw - t - E.WASHER
    out.append(Result("enclosure: screws into the supply", 2.0 - 1e-6 <= depth <= s.screw_depth_max + 1e-6,
                      f"M4 x {P.supply_screw:g} with a washer through a {t:g} mm plate goes {depth:.2f} mm in (at least 2, at most {s.screw_depth_max:g})"))

    # air round the brake resistor
    corner = min(math.hypot(P.res_x + sx * r.overall / 2 - bx, P.res_y - by) - E.BOSS for sx in (-1, 1) for bx, by in E.bosses(p)["upper"][2:])
    gaps = {
        "partition on the left": P.res_x - r.overall / 2 - P.comp_x0,
        "right wall": P.inner_w - (P.res_x + r.overall / 2),
        "top wall": P.inner_l - (P.res_y + r.width / 2),
        "partition below": P.res_y - r.width / 2 - P.comp_y0,
        "nearest screw boss": corner,
        "front of the cover": e.height - r.height,
    }
    near = [f"{k} {v:.1f} mm" for k, v in gaps.items() if v < e.resistor_gap - 1e-6]
    out.append(Result("enclosure: air round the brake resistor", not near,
                      "; ".join(near) + f" (needs {e.resistor_gap:g})" if near else f"at least {min(gaps.values()):.1f} mm to plastic all round"))

    # the thermostat sits against the resistor's flange
    reach = P.res_y - r.width / 2 - P.thermo_y - E.THERMOSTAT[1] / 2
    out.append(Result("enclosure: thermostat beside the resistor", 1.0 <= reach <= 6.0, f"{reach:.1f} mm between its body and the resistor's flange"))

    # holes in the plate
    pl = E.plate(p)
    problems = pl.problems(web=3.0)
    x0, x1, y0, y1 = E.plate_box(p)
    need = web(p.cradle.base_bolt, LY.BASE_HOLE)
    for h in E.holes(p):
        if h.what == "rack clamp" and min(h.x - x0, x1 - h.x, h.y - y0, y1 - h.y) - h.drill / 2 < need - 1e-6:
            problems.append(f"clamp bolt hole at ({h.x:.1f}, {h.y:.1f}) is less than {need:.1f} mm from an edge")
    out.append(Result("holes enclosure_plate", not problems, "; ".join(problems) or f"{len(pl.holes)} holes, at least 3 mm of plate between any two and to the edge"))
    problems = E.bar(p).problems(web=3.0)
    out.append(Result("holes controller_bar", not problems, "; ".join(problems) or "2 holes"))

    # on a rack the plate lies on the upright: nothing may stick out of its back there
    a, z = E.tube_strip(p)
    out_back = [f"{h.what} ({h.screw})" for h in E.holes(p) if a - 4.0 <= h.x <= z + 4.0 and y0 + e.ear <= h.y <= y1 - e.ear
                and (h.depth > t + 1e-6 if h.thread else "behind" in h.screw)]
    over = (min(z, P.lane_mid + c.width / 2) - max(a, P.lane_mid - c.width / 2)) / c.width
    out.append(Result("enclosure: flat on the upright", not out_back and over >= 0.8,
                      ("sticks out behind the plate: " + ", ".join(out_back) + "; " if out_back else "no screw comes through the plate where it lies on the upright; ")
                      + f"{100 * over:.0f}% of the controller's width is over the steel"))

    stress, tension = E.ear_stress(p)
    out.append(Result("load: enclosure ear under a clamp bolt", E.YIELD_ALU / stress >= MARGIN_MIN,
                      f"{stress:.0f} MPa against {E.YIELD_ALU:.0f} MPa ({E.YIELD_ALU / stress:.1f} times), bolts at {E.CLAMP_TORQUE:g} N m pulling {tension / 1000:.1f} kN each"))

    # the bottom ear: clamp bolts, cables and wood screws side by side
    things = [(P.tube_x + sx * P.clamp_dx, p.cradle.base_bolt, "clamp bolt") for sx in (-1, 1)]
    things += [(x, d / 2, f"{n} cable") for n, x, d, _ in E.cables(p)]
    things += [(x, 5.5, "wood screw") for x in (P.wall_x0, P.wall_x1)]
    things.sort()
    tight = [f"{n1} and {n2} {x2 - r2 - x1 - r1:.1f} mm" for (x1, r1, n1), (x2, r2, n2) in zip(things, things[1:]) if x2 - r2 - x1 - r1 < 3.0 - 1e-6]
    slots = min(E.cable_slot(d)[0] - d for _, _, d, _ in E.cables(p))
    out.append(Result("enclosure: cables past the mounting screws", not tight and slots >= 1.0,
                      "; ".join(tight) + " apart (needs 3)" if tight else f"at least 3 mm between any cable and a bolt's washer; openings {slots:g} mm wider than their cables"))

    # heat
    h = E.heat(p)
    wall, onrack = h.rise("wall", E.AVERAGE_ORDINARY), h.rise("rack", E.AVERAGE_ORDINARY)
    out.append(Result("enclosure: heat in an ordinary session", wall <= E.RISE_LIMIT,
                      f"at {E.AVERAGE_ORDINARY:g} W average for {E.SESSION / 60:g} min the plate warms about {wall:.0f} K on a wall and {onrack:.0f} K on a rack "
                      f"(limit {E.RISE_LIMIT:g}); estimates, see the report"))
    return out


def check_enclosure_interference(p: Params) -> list[Result]:
    out = []
    racked = [q for q in A.enclosure_rack_group(p) if not A.is_wire(q)]
    hits = checks.interferences(racked, tolerance=0.05)
    out.append(Result("nothing overlaps, enclosure on a rack", not hits, f"{len(racked)} parts; overlaps: {_fmt(hits)}"))
    walled = [q for q in A.enclosure_wall_group(p) if not A.is_wire(q)]
    own = [q for q in walled if q.name.startswith("wall")]
    rest = [q for q in walled if q not in own]
    wood = tuple((q.name, "wall") for q in own if q.name.startswith("wall_screw"))
    hits = checks.interferences(own, tolerance=0.05, skip=wood) + checks.cross_interferences(own, rest, tolerance=0.05)
    out.append(Result("nothing overlaps, enclosure on a wall", not hits, f"{len(own)} mounting parts against {len(rest)} others; overlaps: {_fmt(hits)}"))
    return out


def check_encoder(p: Params) -> list[Result]:
    """The optional encoder drive: does it fit beside the hub, on the side plate and round its own parts?"""
    L, m, n, k = LY.layout(p), p.motor, p.encoder, p.cradle
    P = N.plan(p)
    out = []
    room = P.u_plate_in - max(P.u_hub_top, P.small_thickness)
    out.append(Result("encoder: room beside the hub", room >= 1.5,
                      f"{m.disc_face_to_locknut:g} mm from the disc face to the side plate; the large pulley with its screw heads takes {P.u_hub_top:.2f}, "
                      f"the small pulley {P.small_thickness:.2f}: {room:.2f} mm to spare (needs 1.5)"))
    gap = P.centre - P.hub_flange / 2 - P.small_flange / 2
    out.append(Result("encoder: belt", P.wrap_teeth >= N.TEETH_IN_MESH_MIN and gap >= 3.0,
                      f"{n.hub_teeth} and {n.sensor_teeth} teeth on a {n.belt_teeth}-tooth belt: shafts {P.centre:.1f} mm apart, {gap:.1f} mm between the pulleys' flanges, "
                      f"{P.wrap_teeth:.1f} teeth in mesh on the small one (at least {N.TEETH_IN_MESH_MIN:g}); encoder ratio {P.ratio}"))
    t = k.plate_thickness
    m6 = N.M6_SCREW - n.base - N.WASHER
    ok = (N.HUB_ENGAGEMENT_MIN <= P.hub_engagement <= m.disc_thread_depth - 0.5 and P.shaft_grip >= N.SHAFT_GRIP_MIN and P.u_shaft_end >= 0.5
          and 4.0 <= m6 <= t + 0.5)
    out.append(Result("encoder: screws", ok,
                      f"hub: M5 x {P.hub_screw:g}, {P.hub_engagement:g} mm of thread in holes {m.disc_thread_depth:g} deep; shaft: M5 x {P.shaft_screw:g}, "
                      f"{P.shaft_grip:.1f} mm in the small pulley, its end {P.u_shaft_end:.1f} mm short of the pulley's face; housing: M6 x {N.M6_SCREW:g}, {m6:.1f} mm in the {t:g} mm plate"))
    # the three holes in the side plate
    z = P.z_shaft
    edge = k.plate_width / 2 - n.screw_dx - N.M6_TAP / 2
    between = n.screw_dx - N.PLATE_HOLE / 2 - N.M6_TAP / 2
    below_washer = L.axle_height - k.axle_washer_diameter / 2 - (z + n.travel + N.BODY / 2)
    above_foot = z - n.travel - N.BODY / 2 - k.foot_leg
    slide = (N.PLATE_HOLE - N.SLEEVE[1]) / 2 - n.travel
    ears = k.plate_width / 2 - (n.screw_dx + 8.0)
    need = web(6.0, N.M6_TAP)
    ok = edge >= need and between >= 6.0 and below_washer >= 5.0 and above_foot >= 2.0 and slide >= 0.15 and ears >= 0.0
    out.append(Result("encoder: holes in the side plate", ok,
                      f"{N.PLATE_HOLE:g} mm hole {L.plate_height - z:.1f} mm from the top end; M6 holes {edge:.1f} mm from the edges (needs {need:.1f}) and {between:.1f} mm from it; "
                      f"the housing stays {above_foot:.1f} mm above the foot and {below_washer:.1f} mm below the axle's washer; "
                      f"{slide:.2f} mm left round the spacer at the end of its {n.travel:g} mm travel"))
    hole, plain = N.plate_section(p)
    out.append(Result("encoder: side plate across the holes", hole * MARGIN_MIN <= loads.STEEL_YIELD,
                      f"{hole:.1f} MPa in bending at full cord force ({plain:.1f} without the holes; limit {loads.STEEL_YIELD:g})"))
    wall = math.hypot(n.board_holes_along / 2, n.board_holes_across / 2) - N.BOARD_PILOT / 2 - N.CHAMBER / 2
    reach = P.housing_length + N.BOARD_THICKNESS
    cup = (N.CHAMBER - N.CUP_DIAMETER) / 2
    ok = 0.5 <= n.air_gap <= 3.0 and wall >= 1.2 and reach <= k.foot_leg and cup >= 1.0
    out.append(Result("encoder: sensor", ok,
                      f"magnet {n.air_gap:g} mm from the sensor (0.5 to 3 allowed); {wall:.2f} mm of plastic round the board's screws; {cup:.2f} mm round the magnet cup; "
                      f"the board's back {reach:.1f} mm off the side plate, inside the foot's {k.foot_leg:g} mm"))
    e = N.angle_error(p)
    out.append(Result("encoder: angle error", e.as_built < e.hall,
                      f"limits, in electrical degrees: {e.trued:.1f} with the pulleys trued, {e.as_built:.1f} as built ({100 * e.loss(e.as_built):.1f} % of the force); "
                      f"Hall sensors alone {e.hall:g} ({100 * e.loss(e.hall):.0f} %)"))
    return out


def check_encoder_interference(p: Params) -> list[Result]:
    floor = _clean(A.with_encoder(A.floor_group(p), p))
    own = [q for q in floor if q.name.startswith("encoder_")]
    rest = [q for q in floor if q not in own]
    hits = checks.interferences(own + [q for q in rest if q.name in ("motor", "side_plate_other")], tolerance=0.05, skip=N.THREADED)
    hits += checks.cross_interferences(own, [q for q in rest if q.name not in ("motor", "side_plate_other")], tolerance=0.05)
    return [Result("nothing overlaps, encoder drive", not hits, f"{len(own)} parts of the drive against {len(rest)} others; overlaps: {_fmt(hits)}")]


def check_drawings(p: Params, folder, kind: str = "steel") -> list[Result]:
    """Read the DXF files back: right size, in millimetres, and the right number of holes."""
    out = []
    expect = {"side_plate": 3, "side_plate_encoder": 6, "rack_rail": 4, "rack_back_bar": 2, "enclosure_plate": len(E.holes(p)), "controller_bar": 2}
    for name, (sk, _, _, _) in drawings.sketches(p, kind).items():
        got = drawings.read_back(folder / f"{name}.dxf")
        bb = sk.bounding_box()
        ok = abs(got["size"][0] - bb.size.X) < 0.01 and abs(got["size"][1] - bb.size.Y) < 0.01 and got["units"] == 4 and got["kinds"].get("CIRCLE", 0) == expect[name]
        out.append(Result(f"drawing {name}.dxf", ok, f"{got['size'][0]:.2f} x {got['size'][1]:.2f} mm, {got['kinds']}"))
    return out


def run(p: Params, drawings_folder=None, log=None, aluminium_folder=None) -> list[Result]:
    results = []
    steps = [check_fit, check_parts, check_flat, check_clearances, check_loads, check_interference, check_enclosure, check_enclosure_interference,
             check_encoder, check_encoder_interference]
    for step in steps:
        got = step(p)
        results += got
        if log:
            for r in got:
                log(r.line())
    for folder, kind in ((drawings_folder, "steel"), (aluminium_folder, "aluminium")):
        if folder is not None:
            got = check_drawings(p, folder, kind)
            results += got
            if log:
                for r in got:
                    log(r.line())
    return results
