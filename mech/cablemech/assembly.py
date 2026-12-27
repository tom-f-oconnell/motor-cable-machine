"""Everything put together, for pictures and checks.

Nothing here changes a part; it only places the parts, and stand-ins for what is bought, the way
they sit in use.  ``floor_group`` is the cradle screwed to a wooden floor; ``rack_group`` is the
same cradle on the rails of the rack clamp, in the same frame (x up the upright, z away from it);
``upright_pose`` turns that so the upright stands.

``with_encoder`` adds the optional belt-driven angle sensor to a cradle group.

``enclosure_group`` is the electronics on their plate under the cover, in the enclosure's own
frame (x across, y up, z out of the plate); ``enclosure_rack_group`` and ``enclosure_wall_group``
add what it hangs on.  ``machine_group`` is the motor low on an upright with the enclosure above
it on the opposite face.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from build123d import Plane, Pos, Rot, mirror
from cad_build.geom import box, reframe

from . import cradle, jigs, rack, standins as S
from . import drum as D
from . import electronics as X
from . import enclosure as E
from . import encoder as N
from . import layout as LY
from .params import Params


@dataclass
class Placed:
    name: str
    shape: object
    color: str
    made: bool = True      # False for bought parts and stand-ins


#: Parts that are made, and how many of each.  (An enclosure on a rack takes two more back bars
#: and two more pads; bom.py counts those.)
QUANTITY = {"drum": 1, "side_plate": 2, "foot": 2, "rack_rail": 2, "rack_back_bar": 2, "rack_pad": 4,
            "jig_plate": 1, "jig_foot": 1, "jig_bar": 1, "gauge_slot": 1,
            "enclosure_plate": 1, "controller_bar": 1, "cover_lower": 1, "cover_upper": 1,
            "board_tray": 1, "joint_block": 1, "joint_cap": 1, "wall_spacer": 4,
            **{name: 1 for name in N.PARTS}}
PRINTED = ("rack_pad", "jig_plate", "jig_foot", "jig_bar", "gauge_slot",
           "cover_lower", "cover_upper", "board_tray", "joint_block", "joint_cap", "wall_spacer", *N.PARTS)
STEEL = ("side_plate", "foot", "rack_rail", "rack_back_bar")
ALUMINIUM = ("enclosure_plate", "controller_bar")
#: Parts of the electronics enclosure (the rest belong to the drum and the motor's mounts).
ENCLOSURE = ALUMINIUM + ("cover_lower", "cover_upper", "board_tray", "joint_block", "joint_cap", "wall_spacer")
#: Parts of the optional encoder drive.
ENCODER = tuple(N.PARTS)


def part(p: Params, name: str):
    """A made part in the frame its module models it in."""
    if name == "drum":
        return D.drum(p)
    if name == "side_plate":
        return cradle.side_plate(p)
    if name == "foot":
        return cradle.foot(p, 1)
    if name == "rack_rail":
        r = rack.rail(p)
        return Pos(-(r.x0 + r.x1) / 2, -r.y0, -r.z) * r.solid()
    if name == "rack_back_bar":
        r = rack.back_bar(p)
        return Pos(-(r.x0 + r.x1) / 2, -r.y0, -r.z) * r.solid()
    if name == "rack_pad":
        return rack.pad(p)
    if name in ("enclosure_plate", "controller_bar"):
        r = E.plate(p) if name == "enclosure_plate" else E.bar(p)
        return Pos(-r.x0, -r.y0, -r.z) * r.solid()
    if name in ("cover_lower", "cover_upper"):
        return E.cover_print(p, name.split("_")[1])
    if name == "board_tray":
        return E.tray(p)
    if name == "joint_block":
        return E.joint_block()
    if name == "joint_cap":
        return E.joint_cap()
    if name == "wall_spacer":
        return E.spacer(p)
    if name in N.PARTS:
        return N.PARTS[name](p)
    return jigs.JIGS[name](p)


def drum_turn(p: Params, wraps: float | None = None) -> float:
    """Angle to turn the drum about its axis so that the cord leaves it at the bottom, towards +x."""
    _, start, _ = D.cord_on_drum(p, wraps)
    return 180.0 - math.degrees(math.atan2(start.Y, start.X))


def drive_group(p: Params, wraps: float | None = None, cord: bool = True) -> list[Placed]:
    """Motor, adapter, drum and everything on the axle."""
    L = LY.layout(p)
    h = L.axle_height
    turn = Rot(0, 0, drum_turn(p, wraps))
    put = lambda shape: S.on_axle(turn * shape, L.y_drum0, h)   # noqa: E731
    out = [
        Placed("motor", S.motor_shell(p, L), "motor", False),
        Placed("axle", S.axle(p, L), "axle", False),
        Placed("adapter", S.on_axle(turn * S.adapter(p), L.y_seat, h), "adapter", False),
        Placed("drum", put(D.drum(p)), "drum"),
    ]
    out += [Placed(f"drum_screw_{i + 1}", put(s), "screw", False) for i, s in enumerate(S.drum_screws(p, L))]
    hw = S.axle_hardware(p, L)
    out += [Placed(f"spacer_{i + 1}", s, "screw", False) for i, s in enumerate(hw["spacers"])]
    out += [Placed(f"axle_washer_{i + 1}", s, "screw", False) for i, s in enumerate(hw["washers"])]
    out += [Placed(f"axle_nut_{i + 1}", s, "screw", False) for i, s in enumerate(hw["nuts"])]
    if cord:
        wound, start, _ = D.cord_on_drum(p, wraps)
        out.append(Placed("cord_wound", put(wound), "cord", False))
        z0 = L.z_groove_first - (L.wraps if wraps is None else min(wraps, L.wraps)) * p.drum.pitch
        out.append(Placed("cord_run", S.cord_run(p, L, (0.0, L.y_drum0 + z0, h - L.pitch_radius), 230.0), "cord", False))
    return out


def cradle_group(p: Params) -> list[Placed]:
    """Side plates, feet, and the screws that join and keep them."""
    L, k = LY.layout(p), p.cradle
    t = k.plate_thickness
    out = [
        Placed("side_plate_drum", Pos(0, L.y_plate_drum, 0) * cradle.side_plate(p), "plate"),
        Placed("side_plate_other", Pos(0, L.y_plate_other - t, 0) * cradle.side_plate(p), "plate"),
        Placed("foot_drum", Pos(0, L.y_heel_drum, 0) * cradle.foot(p, 1), "foot"),
        Placed("foot_other", Pos(0, L.y_heel_other, 0) * cradle.foot(p, -1), "foot"),
    ]
    for name, y_in, side in (("drum", L.y_plate_drum, 1), ("other", L.y_plate_other, -1)):
        y_out = y_in + side * (t + k.foot_thickness)
        for i, sx in enumerate((-1, 1)):
            x, z = sx * k.joint_spacing / 2, k.joint_height
            out.append(Placed(f"joint_bolt_{name}_{i + 1}", S.bolt((x, y_in, z), (x, y_out + side * 12.0, z), k.joint_bolt), "screw", False))
            out.append(Placed(f"joint_nut_{name}_{i + 1}", S.nut((x, y_out, z), (x, y_out + side, z), k.joint_bolt), "screw", False))
        y_face = y_in + side * t
        out.append(Placed(f"keeper_{name}", S.bolt((L.keeper_x, y_face, L.keeper_z), (L.keeper_x, y_face - side * (t - 0.3), L.keeper_z), k.keeper), "screw", False))
    return out


def with_encoder(parts: list[Placed], p: Params) -> list[Placed]:
    """A cradle group with the encoder drive added: the side plate away from the drum gets its
    three extra holes, and the pulleys, belt, housing and sensor go on."""
    L, t = LY.layout(p), p.cradle.plate_thickness
    out = []
    for q in parts:
        if q.name == "side_plate_other":
            q = Placed(q.name, Pos(0, L.y_plate_other - t, 0) * N.side_plate(p), q.color, q.made)
        out.append(q)
    return out + [Placed(name, shape, colour, made) for name, shape, colour, made in N.placed(p)]


def floor_group(p: Params, wraps: float | None = None) -> list[Placed]:
    L, k = LY.layout(p), p.cradle
    out = drive_group(p, wraps) + cradle_group(p)
    out.append(Placed("floor", S.board(p, L), "wood", False))
    for name, y in (("drum", L.y_base_drum), ("other", L.y_base_other)):
        for i, x in enumerate(cradle.base_bolt_xs(p)):
            out.append(Placed(f"floor_screw_{name}_{i + 1}", S.bolt((x, y, k.foot_thickness), (x, y, -p.floor.thickness + 4.0), 8.0), "screw", False))
    return out


def rack_group(p: Params, wraps: float | None = None, upright_length: float = 520.0) -> list[Placed]:
    """The cradle on the rack clamp, in the cradle's frame (the upright lies along x)."""
    L, k, r = LY.layout(p), p.cradle, p.rack
    t = k.plate_thickness
    out = drive_group(p, wraps) + cradle_group(p)
    out.append(Placed("upright", S.upright(p, L, upright_length), "rack", False))
    z_back = L.z_tube - r.tube_depth                     # back face of the upright
    for end, tag in ((1, "a"), (-1, "b")):
        x = end * k.base_bolt_x_outer
        out.append(Placed(f"rack_rail_{tag}", rack.rail(p, end).solid(), "plate"))
        out.append(Placed(f"rack_back_bar_{tag}", rack.back_bar(p, end).solid(), "plate"))
        # a pad under each bar, its lips up the sides of the bar: the back one is turned over
        out.append(Placed(f"rack_pad_front_{tag}", Pos(x, r.offset, L.z_tube) * rack.pad(p), "print"))
        out.append(Placed(f"rack_pad_back_{tag}", Pos(x, r.offset, z_back) * (Rot(180, 0, 0) * rack.pad(p)), "print"))
        z_bar = z_back - r.pad_thickness - t
        for i, y in enumerate((L.clamp_y0, L.clamp_y1)):
            out.append(Placed(f"clamp_bolt_{tag}_{i + 1}", S.bolt((x, y, 0.0), (x, y, 0.0 - L.clamp_bolt_length), k.base_bolt), "screw", False))
            out.append(Placed(f"clamp_nut_{tag}_{i + 1}", S.nut((x, y, z_bar), (x, y, z_bar - 1.0), k.base_bolt), "screw", False))
        for name, y in (("drum", L.y_base_drum), ("other", L.y_base_other)):
            out.append(Placed(f"foot_bolt_{tag}_{name}", S.bolt((x, y, k.foot_thickness), (x, y, -t - 14.0), k.base_bolt), "screw", False))
            out.append(Placed(f"foot_nut_{tag}_{name}", S.nut((x, y, -t), (x, y, -t - 1.0), k.base_bolt), "screw", False))
    return out


def upright_pose(parts: list[Placed]) -> list[Placed]:
    """Turn a rack group so that the upright stands: the cradle's x becomes up, its z points to -x."""
    turn = Rot(0, -90, 0)
    return [Placed(q.name, turn * q.shape, q.color, q.made) for q in parts]


def jig_group(p: Params) -> list[Placed]:
    """Each jig lifted a little off the piece of steel it marks, for a picture.

    The pieces lie the way they are marked out: the flat bar flat, the foot with the outside of
    its flat leg up.  x across the bars, y along them.
    """
    L, k = LY.layout(p), p.cradle
    t, w, h = k.plate_thickness, k.plate_width, L.plate_height
    lift = 16.0
    out = []

    def turned_over(jig, x_edge: float, z_top: float):
        """A jig as printed, turned over onto a face at z_top, its lip over the edge at x_edge."""
        return Pos(x_edge, 0, z_top + jigs.SHEET + lift) * (Rot(0, 180, 0) * jig)

    # side plate: flat, its top end at y = 0, one long edge at x = 0 (mirrored, to lie the way the jig marks it)
    plate = Pos(-w / 2, h, 0) * (Rot(90, 0, 0) * mirror(cradle.side_plate(p), Plane.YZ))
    plate = Pos(0, 0, t) * (mirror(plate, Plane.XY))
    out.append(Placed("side_plate", plate, "plate"))
    out.append(Placed("jig_plate", turned_over(jigs.jig_plate(p), 0.0, t), "print"))

    # foot: heel up at x = x0, flat leg horizontal on top, the other leg hanging down
    x0 = 75.0 + k.foot_leg
    foot = Rot(0, 0, 90) * (Rot(180, 0, 0) * cradle.foot(p, -1))         # turned over, along y
    foot = Pos(x0, k.foot_length / 2, 0) * foot
    out.append(Placed("foot", foot, "foot"))
    out.append(Placed("jig_foot", turned_over(jigs.jig_foot(p), x0, 0.0), "print"))

    # back bar
    x1 = x0 + 45.0 + w
    bar = rack.back_bar(p)
    out.append(Placed("rack_back_bar", Pos(x1 - w / 2 - (bar.x0 + bar.x1) / 2, -bar.y0, -bar.z) * bar.solid(), "plate"))
    out.append(Placed("jig_bar", turned_over(jigs.jig_bar(p), x1, t), "print"))

    out.append(Placed("gauge_slot", Pos(x1 + 45.0, 30.0, 0) * jigs.gauge_slot(p), "print"))
    return out


# ----------------------------------------------------------------------
# electronics enclosure
def enclosure_group(p: Params, cover: bool = True, wires: bool = True) -> list[Placed]:
    """The plate with everything on it, in the enclosure's frame."""
    out = [
        Placed("enclosure_plate", E.plate(p).solid(), "alu"),
        Placed("supply", X.supply(p), "supply", False),
        Placed("thermal_pad", X.pad(p), "pad", False),
        Placed("controller", X.controller(p), "controller", False),
        Placed("controller_bar", E.bar(p).solid(), "alu"),
        Placed("brake_resistor", X.resistor(p), "resistor", False),
        Placed("thermostat", X.thermostat(p), "screw", False),
        Placed("bridge", X.bridge(p), "controller", False),
        Placed("board_tray", X.tray(p), "print"),
        Placed("clamp_board", X.board(p), "board", False),
        Placed("joint_block", X.joint_block(p), "print"),
        Placed("joint_cap", X.joint_cap(p), "print"),
        Placed("earth_screw", X.earth(p), "screw", False),
    ]
    out += [Placed(f"stud_{i + 1}", s, "screw", False) for i, s in enumerate(X.studs(p))]
    out += [Placed(f"tray_screw_{i + 1}", s, "screw", False) for i, s in enumerate(X.tray_screws(p))]
    out += [Placed(f"connector_{i + 1}", s, "connector", False) for i, s in enumerate(X.connectors(p))]
    out += [Placed(f"supply_screw_{i + 1}", s, "screw", False) for i, s in enumerate(X.supply_screws(p))]
    names = [c[0] for c in E.cables(p)]
    out += [Placed(f"cable_clamp_{n}", s, "connector", False) for n, s in zip(names, X.cable_clamps(p))]
    out += [Placed(f"cable_{n}", s, "cable", False) for n, s in zip(names, X.cable_stubs(p))]
    if wires:
        out += [Placed(name, shape, colour, False) for name, shape, colour in X.wires(p)]
    if cover:
        for half in ("lower", "upper"):
            out.append(Placed(f"cover_{half}", E.cover_half(p, half), "print"))
            out += [Placed(f"cover_screw_{half}_{i + 1}", s, "screw", False) for i, s in enumerate(X.cover_screws(p)[half])]
    return out


def is_wire(q: Placed) -> bool:
    """Wires are drawn roughly; they are left out of the overlap checks."""
    return q.name.startswith(("wire_", "lead_", "mains_core", "thermostat_cable"))


def enclosure_rack_group(p: Params, **kw) -> list[Placed]:
    """The enclosure clamped to a rack upright: the plate straight on the steel, two back bars behind."""
    P, k = E.plan(p), p.cradle
    out = enclosure_group(p, **kw)
    out.append(Placed("upright", X.upright(p), "rack", False))
    length = X.clamp_bolt_length(p)
    for tag, bar in zip(("lower", "upper"), X.back_bars(p)):
        y = (bar.y0 + bar.y1) / 2
        out.append(Placed(f"rack_back_bar_{tag}", bar.solid(), "plate"))
        out.append(Placed(f"rack_pad_{tag}", X.back_pad(p, y), "print"))
        for i, sx in enumerate((-1, 1)):
            x = P.tube_x + sx * P.clamp_dx
            out.append(Placed(f"clamp_bolt_{tag}_{i + 1}", S.bolt((x, y, 0.0), (x, y, -length), k.base_bolt), "screw", False))
            out.append(Placed(f"clamp_nut_{tag}_{i + 1}", S.nut((x, y, bar.z), (x, y, bar.z - 1.0), k.base_bolt), "screw", False))
    return out


def enclosure_wall_group(p: Params, **kw) -> list[Placed]:
    """The enclosure on a wall or a board: four wood screws through spacers."""
    e = p.enclosure
    out = enclosure_group(p, **kw)
    out.append(Placed("wall", X.wall_board(p), "wood", False))
    z = -e.plate_thickness - e.spacer
    for i, (x, y) in enumerate(X.wall_points(p)):
        out.append(Placed(f"wall_spacer_{i + 1}", Pos(x, y, z) * E.spacer(p), "print"))
        out.append(Placed(f"wall_screw_{i + 1}", S.bolt((x, y, 0.0), (x, y, z - 15.0), 5.0), "screw", False))
    return out


#: Upright left bare between the feet of the motor's cradle and the enclosure's plate: room for
#: the cables to curve away over the back bar of the motor's clamp.
MACHINE_GAP = 150.0


def machine_lift(p: Params, above: float = MACHINE_GAP) -> float:
    """Height of the enclosure's y = 0 above the middle of the motor, when both are on one upright."""
    return p.cradle.foot_length / 2 + above - E.plate_box(p)[2]


def machine_group(p: Params, above: float = MACHINE_GAP, upright_top: float = 110.0) -> list[Placed]:
    """The motor low on an upright and the enclosure above it, on the opposite face.
    World frame: z up, the motor's side of the upright towards -x."""
    k, r = p.cradle, p.rack
    motor = [q for q in upright_pose(rack_group(p)) if q.name != "upright"]
    P = E.plan(p)
    _, _, y0, y1 = E.plate_box(p)
    t = p.enclosure.plate_thickness
    # enclosure frame -> world: x -> +y, y -> +z, z -> +x; its plate's back on the far face of the upright
    face = k.plate_thickness + r.pad_thickness + r.tube_depth
    lift = machine_lift(p, above)
    put = lambda shape: Pos(face + t, r.offset - P.tube_x, lift) * reframe(shape, (0, 1, 0), (1, 0, 0))   # noqa: E731
    box_parts = [Placed(q.name if q.name.startswith(("cover", "enclosure", "cable")) else f"enclosure_{q.name}", put(q.shape), q.color, q.made)
                 for q in enclosure_rack_group(p, wires=False) if q.name != "upright"]
    z0, z1 = -k.foot_length / 2 - 70.0, lift + y1 + upright_top
    x0, y_mid = k.plate_thickness + r.pad_thickness, r.offset
    tube = box(x0, x0 + r.tube_depth, y_mid - r.tube_width / 2, y_mid + r.tube_width / 2, z0, z1)
    tube -= box(x0 + 3.0, x0 + r.tube_depth - 3.0, y_mid - r.tube_width / 2 + 3.0, y_mid + r.tube_width / 2 - 3.0, z0 - 1.0, z1 + 1.0)
    return motor + box_parts + [Placed("upright", tube, "rack", False)]
