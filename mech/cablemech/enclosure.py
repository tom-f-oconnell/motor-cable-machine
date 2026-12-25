"""Enclosure for the electronics: the ready-made controller, the mains supply, the clamp circuit
and the brake resistor, on one aluminium plate under a printed cover.

Frame, with the box seen from the front the way it hangs:

    x   across, from the inner face of the cover's left wall
    y   up, from the inner face of its bottom wall
    z   out of the plate: the plate's front face is z = 0, its back is z = -thickness

The plate is the chassis, the heat sink and the earth.  The controller, the brake resistor and the
bridge that serves as the clamp's input diode are bolted flat to it; the supply stands on its own
four base holes.  From the left: a lane with the controller at the bottom (motor leads down,
power leads up), the joint block for the lever connectors above it and the clamp board at the
top; a channel for wires; and the supply, its terminals at the bottom, with the brake resistor in
a compartment of its own above it.  Every cable enters through the bottom wall.  Mains stays in
the bottom right corner, apart from the thermostat's two wires.

The cover is two halves that meet at a butt joint; each prints front down with no support.  The
plate's ears, beyond the cover at both ends, take the mounting holes: two bolts each for the
clamp round a rack upright (the same back bars and bolts as the motor's clamp), or four wood
screws on spacers for a wall.
"""

from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass

from cad_build.flat import Flat
from cad_build.geom import box, cached_part, cyl_y, cyl_z, prism_yz, to_print

from . import layout as LY
from .params import Params

# ---- threads and holes
TAP = {"M3": 2.5, "M4": 3.3, "M5": 4.2}          # tap drills
M4_CLEAR = 4.5
WALL_HOLE = 5.5                                   # No. 10 or 5 mm wood screw
WASHER = 0.8                                      # M4 washer
M4_LENGTHS = (6.0, 8.0, 10.0, 12.0, 16.0, 20.0, 25.0, 30.0, 35.0, 40.0, 45.0, 50.0, 55.0, 60.0, 70.0)
ENGAGE_MIN = 3.0                                  # least thread in the plate for an M4 screw
# ---- cover
BOSS = 5.0                                        # radius of the bosses the cover screws pass through
BOSS_INSET = 3.5                                  # middle of a boss from the inner faces of the walls
BOSS_FROM_SPLIT = 7.0
SPLIT_GAP = 0.3                                   # between the two halves
RIB_THICKNESS, RIB_HEIGHT = 3.0, 4.0              # stiffening rib along the split, under the front
PARTITION = 2.0
PARTITION_FLOAT = 1.0                             # partitions stop this short of the plate
FAN_RING = 2.0                                    # wall of the duct between the fan and its grille
FAN_GAP = 1.5                                     # between that duct and the supply
SLOT_PITCH = 12.0                                 # of the vent slots in the side walls
SLOT_FROM_PLATE, SLOT_FROM_FRONT = 8.0, 9.0
# ---- controller
PAD = 0.5                                         # thermal pad under the controller
BAR_WIDTH = 20.0
BAR_END = 7.0                                     # bar beyond the middle of a stud
STUD_SIDE = 6.0                                   # middle of a stud from the side of the controller
NUT = 5.0                                         # M4 nyloc nut
# ---- joint block: four lever connectors, WAGO 221-613
CONNECTOR = (22.9, 21.1, 10.1)                    # across the three ports, along the wires, thickness
POCKET_SLACK = 0.3
BLOCK_RIB = 1.6
BLOCK_BASE = 2.0
BLOCK_MID = 9.0                                   # between the two rows: takes the screw
BLOCK_LIP = 1.2                                   # low lip in front of each row's ports
CAP = 3.0
# ---- board tray
TRAY_FLOOR = 4.0
TRAY_UNDER_HEAD = 2.0                             # tray left under the heads of its two screws
TRAY_RIM = 2.5
TRAY_CLEAR = 0.4
TRAY_CORNER = 12.0
TRAY_POST = 7.5
TRAY_SCREWS = 20.0                                # its two screws, either side of the middle
SOLDER_SPACE = 2.5                                # between the longest solder tail and the tray
# ---- bought parts bolted to the plate
BRIDGE = (28.6, 11.2)                             # KBPC5010: side of the square, height of the case
THERMOSTAT = (23.8, 16.0, 12.0)                   # Cantherm CS7: hole pitch, body, height
RESISTOR_FLANGE = 3.5
END_GAP = 3.0
CLIP_Y = 14.0                                     # cable clamps, from the inside of the bottom wall
CLIP_TAB = 1.6
RACK_EDGE = LY.EDGE                               # middle of a clamp bolt from the edge of the plate
TUBE_WALL = 3.0                                   # of the rack's upright, for the heat estimate
CLAMP_TORQUE = 8.0                                # N m on the clamp bolts: they hold a few kilograms
YIELD_ALU = 240.0                                 # MPa, 6061-T6


@dataclass(frozen=True)
class Hole:
    """A hole in the plate, and what goes in it."""

    what: str
    x: float
    y: float
    drill: float
    thread: str = ""          # "" for a plain hole
    screw: str = ""
    depth: float = 0.0        # of thread in the plate (tapped holes)

    @property
    def label(self) -> str:
        return f"{self.thread} tapped" if self.thread else f"{self.drill:g} mm"


@dataclass(frozen=True)
class Plan:
    """Where everything is, in the frame above."""

    inner_w: float
    inner_l: float
    split_y: float
    # lane
    lane_x0: float
    lane_x1: float
    ctrl_y0: float            # controller: the end its motor leads leave from
    ctrl_y1: float
    bar_y: float
    stud_dx: float            # studs, either side of the middle of the lane
    stud_length: float
    block_y0: float
    block_y1: float
    block_w: float
    tray_y0: float
    tray_y1: float
    tray_w: float
    board_z: float            # underside of the board
    # supply
    psu_x0: float
    psu_x1: float
    psu_y0: float             # terminal end
    psu_y1: float
    fan_x: float
    fan_y: float
    # brake resistor compartment
    comp_x0: float            # inner faces of its two partitions
    comp_y0: float
    res_x: float
    res_y: float
    thermo_x: float
    thermo_y: float
    # small things
    bridge_x: float
    bridge_y: float
    earth_x: float
    earth_y: float
    motor_x: float            # cables through the bottom wall
    signal_x: float
    mains_x: float
    # mounting
    tube_x: float             # middle of the rack upright behind the plate
    clamp_dx: float           # clamp bolts, either side of it
    wall_x0: float            # wood screws for a wall
    wall_x1: float
    supply_screw: float       # length of the screws into the supply's base
    cover_screw: float

    @property
    def lane_mid(self) -> float:
        return (self.lane_x0 + self.lane_x1) / 2

    @property
    def psu_mid(self) -> float:
        return (self.psu_x0 + self.psu_x1) / 2

    @property
    def tray_mid(self) -> float:
        return (self.tray_y0 + self.tray_y1) / 2

    @property
    def block_mid(self) -> float:
        return (self.block_y0 + self.block_y1) / 2


def _key(p: Params):
    return repr(dataclasses.asdict(p))


def _screw(lengths, low: float, high: float | None = None) -> float:
    """Shortest standard length that is at least ``low`` (and at most ``high``, else the longest below it)."""
    fits = [s for s in lengths if s >= low and (high is None or s <= high)]
    if fits:
        return fits[0]
    below = [s for s in lengths if high is not None and s <= high]
    return below[-1] if below else lengths[-1]


def stud_length(p: Params, height: float) -> float:
    """Length of the studs for a controller this high: through the plate, the pad, the case, the
    bar, a washer and a nyloc nut, and a millimetre over.  They are cut from threaded rod."""
    t = p.enclosure.plate_thickness
    return float(math.ceil(t + PAD + height + t + WASHER + NUT + 1.0))


def block_size() -> tuple[float, float]:
    """Joint block: across, and along the wires."""
    cw, cd, _ = CONNECTOR
    return 2 * (cw + POCKET_SLACK) + 3 * BLOCK_RIB, 2 * (cd + POCKET_SLACK + BLOCK_LIP) + BLOCK_MID


def tray_size(p: Params) -> tuple[float, float]:
    """Board tray without its two screw posts: across, and along the board."""
    b = p.board
    return b.width + 2 * (TRAY_CLEAR + TRAY_RIM), b.length + 2 * (TRAY_CLEAR + TRAY_RIM)


def plan(p: Params) -> Plan:
    e, s, c, r, b, k = p.enclosure, p.supply, p.controller, p.resistor, p.board, p.rack
    t = e.plate_thickness
    lane0, lane1 = e.gap_left, e.gap_left + e.lane
    mid = (lane0 + lane1) / 2
    psu_x0 = lane1 + e.channel
    psu_x1 = psu_x0 + s.width
    inner_w = psu_x1 + e.gap_right
    psu_y0, psu_y1 = e.zone_mains, e.zone_mains + s.length

    # up the lane
    ctrl_y0 = e.zone_junction
    ctrl_y1 = ctrl_y0 + c.length
    block_w, block_d = block_size()
    block_y0 = ctrl_y1 + e.bay_slack + e.lead_room
    block_y1 = block_y0 + block_d
    tray_w, tray_l = tray_size(p)
    tray_y0 = block_y1 + e.wire_room
    tray_y1 = tray_y0 + tray_l
    lane_top = tray_y1 + END_GAP

    # above the supply: a partition, the thermostat's strip, the resistor, air
    comp_y0 = psu_y1 + 2.0 + PARTITION
    thermo_y = comp_y0 + e.thermostat_strip / 2
    res_y = comp_y0 + e.thermostat_strip + r.width / 2
    comp_top = res_y + r.width / 2 + e.resistor_gap
    res_x = (psu_x0 + psu_x1) / 2
    comp_x0 = res_x - r.overall / 2 - e.resistor_gap
    inner_l = float(math.ceil(max(lane_top, comp_top)))

    # the rack's upright goes behind the lane, as near its middle as the clamp bolts allow
    clamp_dx = k.tube_width / 2 + k.bolt_gap + p.cradle.base_bolt / 2
    plate_x0 = -(e.wall + e.margin)
    tube_x = max(mid, plate_x0 + RACK_EDGE + clamp_dx)

    # cables at the bottom, left to right: clamp bolt, motor cable, signal cable, then the wood
    # screw and the other clamp bolt, whichever way round they fit
    washer = p.cradle.base_bolt                        # radius of the washer under a clamp bolt's head
    motor_x = tube_x - clamp_dx + washer + 4.0 + e.motor_cable / 2 + 1.0
    signal_x = motor_x + e.motor_cable / 2 + 4.0 + e.signal_cable / 2 + 1.5
    wall_x0 = signal_x + e.signal_cable / 2 + 8.0 + WALL_HOLE
    if wall_x0 + WALL_HOLE + 3.0 > tube_x + clamp_dx - washer:
        wall_x0 = tube_x + clamp_dx + washer + 3.0 + WALL_HOLE
    mains_x = psu_x1 - s.terminal_first - s.terminal_pitch      # under the middle one of L, N and earth

    cover_stack = e.height + e.front + WASHER
    return Plan(
        inner_w=inner_w, inner_l=inner_l, split_y=inner_l / 2,
        lane_x0=lane0, lane_x1=lane1, ctrl_y0=ctrl_y0, ctrl_y1=ctrl_y1,
        bar_y=ctrl_y1 - c.bar_from_end, stud_dx=c.width / 2 + STUD_SIDE, stud_length=stud_length(p, c.height),
        block_y0=block_y0, block_y1=block_y1, block_w=block_w,
        tray_y0=tray_y0, tray_y1=tray_y1, tray_w=tray_w, board_z=TRAY_FLOOR + b.underside + SOLDER_SPACE,
        psu_x0=psu_x0, psu_x1=psu_x1, psu_y0=psu_y0, psu_y1=psu_y1,
        fan_x=psu_x0 + s.fan_from_side, fan_y=psu_y1 - s.fan_from_end,
        comp_x0=comp_x0, comp_y0=comp_y0, res_x=res_x, res_y=res_y, thermo_x=res_x, thermo_y=thermo_y,
        bridge_x=lane1 + e.channel / 2, bridge_y=10.0 + BRIDGE[0] / 2,
        earth_x=inner_w - 15.0, earth_y=30.0,
        motor_x=motor_x, signal_x=signal_x, mains_x=mains_x,
        tube_x=tube_x, clamp_dx=clamp_dx, wall_x0=wall_x0, wall_x1=inner_w - 7.0,
        supply_screw=_screw(M4_LENGTHS, t + WASHER + 2.0, t + WASHER + s.screw_depth_max),
        cover_screw=_screw(M4_LENGTHS, cover_stack + ENGAGE_MIN),
    )


# ----------------------------------------------------------------------
# outlines
def cover_box(p: Params) -> tuple[float, float, float, float]:
    """Outside of the cover: x0, x1, y0, y1."""
    P, w = plan(p), p.enclosure.wall
    return -w, P.inner_w + w, -w, P.inner_l + w


def plate_box(p: Params) -> tuple[float, float, float, float]:
    e = p.enclosure
    x0, x1, y0, y1 = cover_box(p)
    return x0 - e.margin, x1 + e.margin, y0 - e.ear, y1 + e.ear


def ear_y(p: Params) -> tuple[float, float]:
    """Height of the mounting holes in the bottom and the top ear."""
    _, _, y0, y1 = plate_box(p)
    return y0 + p.enclosure.ear / 2, y1 - p.enclosure.ear / 2


def tube_strip(p: Params) -> tuple[float, float]:
    """The part of the plate that lies on the rack's upright: x0, x1."""
    P = plan(p)
    return P.tube_x - p.rack.tube_width / 2, P.tube_x + p.rack.tube_width / 2


def bosses(p: Params) -> dict[str, list[tuple[float, float]]]:
    """Middles of the screw bosses of each half of the cover."""
    P = plan(p)
    a, b = BOSS_INSET, P.inner_w - BOSS_INSET
    return {
        "lower": [(a, BOSS_INSET), (b, BOSS_INSET), (a, P.split_y - BOSS_FROM_SPLIT), (b, P.split_y - BOSS_FROM_SPLIT)],
        "upper": [(a, P.split_y + BOSS_FROM_SPLIT), (b, P.split_y + BOSS_FROM_SPLIT), (a, P.inner_l - BOSS_INSET), (b, P.inner_l - BOSS_INSET)],
    }


def cables(p: Params) -> list[tuple[str, float, float, float]]:
    """(name, x, diameter, x of its clamp's screw) for the cables through the bottom wall."""
    P, e = plan(p), p.enclosure
    return [
        ("motor", P.motor_x, e.motor_cable, P.motor_x - e.motor_cable / 2 - 7.0),
        ("signal", P.signal_x, e.signal_cable, P.signal_x + e.signal_cable / 2 + 7.0),
        ("mains", P.mains_x, e.mains_cable, P.mains_x - e.mains_cable / 2 - 7.0),
    ]


def supply_holes(p: Params) -> list[tuple[float, float]]:
    P, s = plan(p), p.supply
    return [(P.psu_mid + sx * s.hole_pitch_across / 2, P.psu_y0 + s.hole_from_end + i * s.hole_pitch_long) for i in (0, 1) for sx in (-1, 1)]


def terminal_x(p: Params, n: int) -> float:
    """Middle of the supply's terminal ``n`` (1 = AC line ... 9 = +V): the line side is on the right."""
    P, s = plan(p), p.supply
    return P.psu_x1 - s.terminal_first - (n - 1) * s.terminal_pitch


def holes(p: Params) -> list[Hole]:
    """Every hole in the plate."""
    P, e, r = plan(p), p.enclosure, p.resistor
    t = e.plate_thickness
    out = []
    cover_depth = P.cover_screw - (e.height + e.front + WASHER)
    for half, pts in bosses(p).items():
        for x, y in pts:
            out.append(Hole(f"cover, {half} half", x, y, TAP["M4"], "M4", f"M4 x {P.cover_screw:g} socket head cap screw with washer", cover_depth))
    for x, y in supply_holes(p):
        out.append(Hole("supply", x, y, M4_CLEAR, "", f"M4 x {P.supply_screw:g} pan head screw with washer, from behind"))
    for sx in (-1, 1):
        out.append(Hole("controller bar", P.lane_mid + sx * P.stud_dx, P.bar_y, TAP["M4"], "M4", f"M4 threaded rod, {P.stud_length:g} mm, with washer and nyloc nut", t))
    for sx in (-1, 1):
        for sy in (-1, 1):
            out.append(Hole("brake resistor", P.res_x + sx * r.hole_pitch_long / 2, P.res_y + sy * r.hole_pitch_across / 2, TAP["M4"], "M4",
                            "M4 x 8 pan head screw with washer", 8.0 - RESISTOR_FLANGE - WASHER))
    for sx in (-1, 1):
        out.append(Hole("thermostat", P.thermo_x + sx * THERMOSTAT[0] / 2, P.thermo_y, TAP["M3"], "M3", "M3 x 6 pan head screw", 6.0 - 0.8))
    out.append(Hole("bridge", P.bridge_x, P.bridge_y, TAP["M5"], "M5", "M5 x 16 pan head screw with washer", 16.0 - BRIDGE[1] - 1.0))
    for sy in (-1, 1):
        out.append(Hole("board tray", P.lane_mid, P.tray_mid + sy * TRAY_SCREWS, TAP["M4"], "M4", "M4 x 6 pan head screw", 6.0 - TRAY_UNDER_HEAD))
    block = BLOCK_BASE + CONNECTOR[2] + CAP + WASHER
    block_screw = _screw(M4_LENGTHS, block + ENGAGE_MIN, block + t)
    out.append(Hole("joint block", P.lane_mid, P.block_mid, TAP["M4"], "M4", f"M4 x {block_screw:g} pan head screw with washer", block_screw - block))
    for name, _, _, sx in cables(p):
        out.append(Hole(f"cable clamp, {name}", sx, CLIP_Y, TAP["M4"], "M4", "M4 x 6 pan head screw with washer", 6.0 - CLIP_TAB - WASHER))
    out.append(Hole("earth", P.earth_x, P.earth_y, TAP["M4"], "M4", "M4 x 10 pan head screw, two toothed washers", 10.0 - 4.0))
    lo, hi = ear_y(p)
    for y in (lo, hi):
        for sx in (-1, 1):
            out.append(Hole("rack clamp", P.tube_x + sx * P.clamp_dx, y, LY.BASE_HOLE, "", f"M{p.cradle.base_bolt:g} clamp bolt"))
        for x in (P.wall_x0, P.wall_x1):
            out.append(Hole("wall", x, y, WALL_HOLE, "", "No. 10 (5 mm) wood screw through a spacer"))
    return out


def plate(p: Params) -> Flat:
    e = p.enclosure
    x0, x1, y0, y1 = plate_box(p)
    t = e.plate_thickness
    return Flat("enclosure_plate", x0, x1, y0, y1, t, -t, [(h.x, h.y, h.drill) for h in holes(p)],
                note=f"{t:g} mm ({t / 25.4:.3g} in) aluminium 6061")


def bar(p: Params) -> Flat:
    """The bar that holds the controller down, on two studs."""
    P, e, c = plan(p), p.enclosure, p.controller
    half = P.stud_dx + BAR_END
    return Flat("controller_bar", P.lane_mid - half, P.lane_mid + half, P.bar_y - BAR_WIDTH / 2, P.bar_y + BAR_WIDTH / 2, e.plate_thickness, PAD + c.height,
                [(P.lane_mid - P.stud_dx, P.bar_y, M4_CLEAR), (P.lane_mid + P.stud_dx, P.bar_y, M4_CLEAR)],
                note=f"{e.plate_thickness:g} mm aluminium, from the same sheet as the plate")


# ----------------------------------------------------------------------
# cover
def _rows(y0: float, y1: float, pitch: float, skip=()) -> list[float]:
    """Evenly spaced positions between y0 and y1, leaving out those inside any (lo, hi) of ``skip``."""
    n = int((y1 - y0) // pitch)
    if n < 0:
        return []
    start = (y0 + y1) / 2 - n * pitch / 2
    ys = [start + i * pitch for i in range(n + 1)]
    return [y for y in ys if not any(lo <= y <= hi for lo, hi in skip)]


def front_slots(p: Params) -> list[tuple[float, float, float, float]]:
    """Vent slots through the front of the cover: x0, x1, y0, y1 of each."""
    P, e, s = plan(p), p.enclosure, p.supply
    v = e.vent
    pitch = 2 * v + 1.0
    near_split = [(P.split_y - RIB_THICKNESS - v - 1.0, P.split_y + RIB_THICKNESS + v + 1.0)]
    out = []

    def field(x0, x1, y0, y1, skip=()):
        columns = [(x0, x1)] if x1 - x0 <= 46.0 else [(x0, (x0 + x1) / 2 - 3.0), ((x0 + x1) / 2 + 3.0, x1)]
        for y in _rows(y0 + v / 2, y1 - v / 2, pitch, tuple(near_split) + tuple(skip)):
            out.extend((a, b, y - v / 2, y + v / 2) for a, b in columns)

    ring = s.fan_diameter / 2 + 1.0 + FAN_RING
    # over the controller
    field(P.lane_mid - 20.0, P.lane_mid + 20.0, P.ctrl_y0 + 6.0, P.ctrl_y1 - 6.0)
    # over the supply, up to the fan's duct
    field(P.psu_x0 + 12.0, P.psu_x1 - 12.0, P.psu_y0 + 22.0, P.fan_y - ring - 5.0)
    # over the brake resistor
    field(P.comp_x0 + 8.0, P.inner_w - 12.0, P.comp_y0 + 5.0, P.inner_l - 7.0)
    # fan grille: bars across a circle
    radius = s.fan_diameter / 2 - 1.0
    for y in _rows(P.fan_y - radius + v / 2 + 1.0, P.fan_y + radius - v / 2 - 1.0, v + 3.0, near_split):
        reach = radius**2 - (abs(y - P.fan_y) + v / 2) ** 2
        if reach > 36.0:
            half = math.sqrt(reach)
            out.append((P.fan_x - half, P.fan_x + half, y - v / 2, y + v / 2))
    return out


def wall_slots(p: Params) -> dict[str, list[float]]:
    """Heights (y) of the vent slots in the left and the right wall."""
    P, e = plan(p), p.enclosure
    near = BOSS + e.vent / 2 + 2.0
    by_boss = [(y - near, y + near) for pts in bosses(p).values() for _, y in pts]
    by_partition = [(P.comp_y0 - PARTITION - e.vent / 2 - 2.0, P.comp_y0 + e.vent / 2 + 2.0)]
    return {
        "left": _rows(P.ctrl_y0 + 4.0, P.ctrl_y1 - 4.0, SLOT_PITCH, by_boss),
        "right": _rows(P.psu_y0 + 20.0, P.inner_l - 12.0, SLOT_PITCH, by_boss + by_partition),
    }


def cable_slot(d: float) -> tuple[float, float]:
    """Width and height of the opening for a cable of diameter ``d``."""
    return d + 1.5, d + 3.0


@cached_part(_key)
def cover(p: Params):
    """The whole cover, before it is cut in two."""
    P, e, s = plan(p), p.enclosure, p.supply
    H, T = e.height, e.front
    x0, x1, y0, y1 = cover_box(p)
    shell = box(x0, x1, y0, y1, 0.0, H + T) - box(0.0, P.inner_w, 0.0, P.inner_l, -1.0, H)

    adds = [cyl_z(BOSS, 0.0, H, x, y) for pts in bosses(p).values() for x, y in pts]
    # brake resistor compartment
    adds.append(box(P.comp_x0 - PARTITION, P.inner_w, P.comp_y0 - PARTITION, P.comp_y0, PARTITION_FLOAT, H))
    adds.append(box(P.comp_x0 - PARTITION, P.comp_x0, P.comp_y0 - PARTITION, P.inner_l, PARTITION_FLOAT, H))
    # duct from the grille down to the fan
    r_in = s.fan_diameter / 2 + 1.0
    adds.append(cyl_z(r_in + FAN_RING, s.height + FAN_GAP, H, P.fan_x, P.fan_y) - cyl_z(r_in, s.height, H + 1.0, P.fan_x, P.fan_y))
    # a rib along each side of the split
    g = SPLIT_GAP / 2
    adds.append(box(0.0, P.inner_w, P.split_y - g - RIB_THICKNESS, P.split_y - g, H - RIB_HEIGHT, H))
    adds.append(box(0.0, P.inner_w, P.split_y + g, P.split_y + g + RIB_THICKNESS, H - RIB_HEIGHT, H))
    shell = shell + adds

    cuts = [cyl_z(M4_CLEAR / 2, -1.0, H + T + 1.0, x, y) for pts in bosses(p).values() for x, y in pts]
    cuts += [box(a, b, c, d, H - 1.0, H + T + 1.0) for a, b, c, d in front_slots(p)]
    # side walls: slots with a pointed end towards the plate, which is the top as they print
    a = e.vent / 2
    z_lo, z_hi = SLOT_FROM_PLATE, H - SLOT_FROM_FRONT
    slots = wall_slots(p)
    for side, xa, xb in (("left", x0 - 1.0, 1.0), ("right", P.inner_w - 1.0, x1 + 1.0)):
        for y in slots[side]:
            cuts.append(prism_yz([(y - a, z_hi), (y + a, z_hi), (y + a, z_lo + a), (y, z_lo), (y - a, z_lo + a)], xa, xb))
    # cables: openings in the bottom wall that are open towards the plate
    for _, x, d, _ in cables(p):
        w, h = cable_slot(d)
        cuts.append(box(x - w / 2, x + w / 2, y0 - 1.0, 1.0, -1.0, h - w / 2))
        cuts.append(cyl_y(w / 2, y0 - 1.0, 1.0, x, h - w / 2))
    # wires into the brake resistor's compartment, beside the thermostat
    cuts.append(box(P.comp_x0 - PARTITION - 1.0, P.comp_x0 + 1.0, P.comp_y0 + 2.0, P.comp_y0 + 16.0, 0.0, 14.0))
    return shell - cuts


def cover_half(p: Params, which: str):
    """One half of the cover, where it sits on the plate."""
    P, e = plan(p), p.enclosure
    x0, x1, y0, y1 = cover_box(p)
    g = SPLIT_GAP / 2
    top = e.height + e.front + 1.0
    keep = box(x0 - 1.0, x1 + 1.0, y0 - 1.0, P.split_y - g, -1.0, top) if which == "lower" else box(x0 - 1.0, x1 + 1.0, P.split_y + g, y1 + 1.0, -1.0, top)
    return cover(p) & keep


def cover_print(p: Params, which: str):
    """A half of the cover as it prints: front down."""
    return to_print(cover_half(p, which), (0, 0, -1))


# ----------------------------------------------------------------------
# small printed parts, each in the frame it prints in
@cached_part(_key)
def tray(p: Params):
    """Tray for the clamp board: x across the board, y along it, the middle of the board at the origin.

    The board drops in between four corner pieces and rests on a ledge in each.  A screw with a
    large washer on a post at the middle of each long side holds it down.  The tray's own two
    screws are under the board, so it goes on the plate first.
    """
    b = p.board
    hw, hl = b.width / 2 + TRAY_CLEAR, b.length / 2 + TRAY_CLEAR
    ow, ol = hw + TRAY_RIM, hl + TRAY_RIM
    ledge = TRAY_FLOOR + b.underside + SOLDER_SPACE
    top = ledge + b.thickness

    def span(sign, a, c):
        return (min(sign * a, sign * c), max(sign * a, sign * c))

    body = box(-ow, ow, -ol, ol, 0.0, TRAY_FLOOR)
    adds = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            adds.append(box(*span(sx, ow - TRAY_CORNER, ow), *span(sy, hl, ol), TRAY_FLOOR, top + 1.0))
            adds.append(box(*span(sx, hw, ow), *span(sy, ol - TRAY_CORNER, ol), TRAY_FLOOR, top + 1.0))
            adds.append(box(*span(sx, hw - 3.0, hw), *span(sy, hl - 3.0, hl), TRAY_FLOOR, ledge))
        adds.append(box(*span(sx, hw, hw + TRAY_POST), -5.0, 5.0, 0.0, top))
    body = body + adds
    cuts = []
    for sx in (-1, 1):
        cuts.append(cyl_z(1.3, top - 9.0, top + 1.0, sx * (hw + 3.5), 0.0))
    for sy in (-1, 1):
        cuts.append(cyl_z(M4_CLEAR / 2, -1.0, TRAY_FLOOR + 1.0, 0.0, sy * TRAY_SCREWS))
        cuts.append(cyl_z(4.3, TRAY_UNDER_HEAD, TRAY_FLOOR + 1.0, 0.0, sy * TRAY_SCREWS))
    return body - cuts


def pockets() -> list[tuple[float, float, int]]:
    """Middles of the joint block's four pockets, and which way each one's ports face along y."""
    cw, cd, _ = CONNECTOR
    px, py = cw + POCKET_SLACK, cd + POCKET_SLACK
    return [(sx * (BLOCK_RIB / 2 + px / 2), sy * (BLOCK_MID / 2 + py / 2), sy) for sy in (-1, 1) for sx in (-1, 1)]


def joint_block():
    """Holder for four lever connectors, two with their ports down and two with them up.

    x across, y along the wires, the screw at the origin.
    """
    _, _, ch = CONNECTOR
    w, d = block_size()
    rib = BLOCK_BASE + 0.8 * ch
    body = box(-w / 2, w / 2, -d / 2, d / 2, 0.0, BLOCK_BASE)
    adds = [box(x, x + BLOCK_RIB, -d / 2, d / 2, BLOCK_BASE, rib) for x in (-w / 2, -BLOCK_RIB / 2, w / 2 - BLOCK_RIB)]
    adds.append(box(-w / 2, w / 2, -BLOCK_MID / 2, BLOCK_MID / 2, BLOCK_BASE, rib))
    adds.append(cyl_z(BLOCK_MID / 2, BLOCK_BASE, BLOCK_BASE + ch - 0.3))
    for sy in (-1, 1):       # a low lip in front of the ports
        adds.append(box(-w / 2, w / 2, min(sy * (d / 2 - BLOCK_LIP), sy * d / 2), max(sy * (d / 2 - BLOCK_LIP), sy * d / 2), BLOCK_BASE, BLOCK_BASE + BLOCK_LIP))
    return body + adds - cyl_z(M4_CLEAR / 2, -1.0, BLOCK_BASE + ch + 1.0)


def joint_cap():
    """Plate that the joint block's screw presses onto the four connectors."""
    w, d = block_size()
    return box(-w / 2, w / 2, -d / 2, d / 2, 0.0, CAP) - cyl_z(M4_CLEAR / 2, -1.0, CAP + 1.0)


@cached_part(_key)
def spacer(p: Params):
    """Holds the plate off a wall, round one of the four wood screws."""
    h = p.enclosure.spacer
    return cyl_z(9.0, 0.0, h) - cyl_z(WALL_HOLE / 2, -1.0, h + 1.0)


# ----------------------------------------------------------------------
# known controllers
#: name -> (length, width, height) of the case, from the makers' listings.
CONTROLLERS = {
    "Flipsky 75100 Pro V2.0": (103.0, 58.0, 27.7),
    "Flipsky 75100 with aluminium PCB (V2.0)": (103.0, 58.0, 24.0),
    "Flipsky 75200 Pro V2.0": (130.0, 67.7, 39.4),
    "Makerbase MKSESC 75200 V2": (130.0, 67.7, 28.1),
}


def controller_fit(p: Params, size: tuple[float, float, float]) -> list[str]:
    """What stops a controller of this size going in the box as the parameters stand (empty: it fits)."""
    P, e = plan(p), p.enclosure
    length, width, height = size
    out = []
    room = P.block_y0 - e.lead_room - P.ctrl_y0
    if length > room + 1e-6:
        out.append(f"{length:g} mm long, the bay takes {room:g} (set controller.length)")
    if width > 2 * (P.stud_dx - STUD_SIDE) + 1e-6:
        out.append(f"{width:g} mm wide, the studs are set for {2 * (P.stud_dx - STUD_SIDE):g} (set controller.width; over {e.lane - 22:g} also enclosure.lane)")
    top = stud_length(p, height) - e.plate_thickness
    if top > e.height - 2.0 + 1e-6:
        out.append(f"{height:g} mm high: the studs would end {top:.1f} mm above the plate under a cover {e.height:g} mm high inside (set enclosure.height)")
    return out


def ear_stress(p: Params, torque: float = CLAMP_TORQUE) -> tuple[float, float]:
    """Bending stress (MPa) in an ear of the plate where a clamp bolt pulls it down beside the
    upright, and the bolt's tension (N).  The ear is taken to bend over twice its own length."""
    e, k = p.enclosure, p.rack
    d = p.cradle.base_bolt
    tension = torque * 1000.0 / (0.2 * d)
    arm = k.bolt_gap + d / 2
    modulus = 2 * e.ear * e.plate_thickness**2 / 6
    return tension * arm / modulus, tension


# ----------------------------------------------------------------------
# heat
K_ALU, RHO_ALU, CP_ALU = 167.0, 2700.0, 896.0      # 6061: W/m K, kg/m3, J/kg K
K_STEEL = 50.0
H_FREE = 5.0             # W/m2 K from an upright bare aluminium face to still air, a few tens of kelvin warmer
H_GAP = 3.5              # the back of the plate, a spacer's width from a wall
H_INSIDE = 2.0           # the front of the plate, under the slotted cover
H_TUBE = 9.0             # a painted steel tube: convection and radiation
INSIDE_SHARE = 0.4       # of the plate under the cover that is not hidden by a part
SESSION = 45 * 60.0      # seconds
AVERAGE_ORDINARY = 15.0  # W into the plate, averaged over a session of ordinary sets
AVERAGE_HARD = 45.0      # W: every set fast and near the largest force
SET_HARD = 8000.0        # J from one such set (200 W for 40 s)
RISE_LIMIT = 25.0        # K: what the ordinary session may warm the plate by
ROOM = 25.0


@dataclass(frozen=True)
class Heat:
    plate_mass: float        # kg
    capacity: float          # J/K
    to_air_wall: float       # W/K, on spacers on a wall
    to_air_rack: float       # W/K, clamped to a steel upright
    spread: float            # K/W from under the brake resistor to the rest of the plate

    def rise(self, mount: str, power: float, seconds: float = SESSION) -> float:
        """Kelvin the plate is above the room after ``seconds`` at an average ``power``."""
        g = self.to_air_wall if mount == "wall" else self.to_air_rack
        return power / g * (1.0 - math.exp(-seconds * g / self.capacity))

    def steady(self, mount: str, rise: float) -> float:
        """Average watts the plate sheds for good at a given rise."""
        return rise * (self.to_air_wall if mount == "wall" else self.to_air_rack)


def heat(p: Params) -> Heat:
    """Rough figures for how warm the plate gets.  Hand estimates, not measurements."""
    e, r, k = p.enclosure, p.resistor, p.rack
    x0, x1, y0, y1 = plate_box(p)
    cx0, cx1, cy0, cy1 = cover_box(p)
    area = (x1 - x0) * (y1 - y0) * 1e-6
    under_cover = (cx1 - cx0) * (cy1 - cy0) * 1e-6
    t = e.plate_thickness * 1e-3
    mass = area * t * RHO_ALU
    front = (area - under_cover) * H_FREE + under_cover * INSIDE_SHARE * H_INSIDE
    wall = area * H_GAP + front
    on_tube = k.tube_width * (y1 - y0) * 1e-6
    perimeter = 2 * (k.tube_width + k.tube_depth) * 1e-3
    section = perimeter * TUBE_WALL * 1e-3
    fins = 2 * math.sqrt(H_TUBE * perimeter * K_STEEL * section)       # the upright, both ways from the plate
    rack = (area - on_tube) * H_FREE + front + fins
    # from the resistor's footprint outwards through the plate, to a radius where most of the plate is
    r_in = math.sqrt(r.length * r.width / math.pi) * 1e-3
    r_out = math.sqrt(area / math.pi)
    spread = math.log(r_out / r_in) / (2 * math.pi * K_ALU * t)
    return Heat(mass, mass * CP_ALU, wall, rack, spread)


# ----------------------------------------------------------------------
# text for the report
def facts(p: Params) -> list[str]:
    P, e, s, c = plan(p), p.enclosure, p.supply, p.controller
    x0, x1, y0, y1 = plate_box(p)
    cx0, cx1, cy0, cy1 = cover_box(p)
    half_lower = P.split_y - SPLIT_GAP / 2 - cy0
    half_upper = cy1 - P.split_y - SPLIT_GAP / 2
    return [
        f"Plate: {x1 - x0:g} x {y1 - y0:g} mm of {e.plate_thickness:g} mm ({e.plate_thickness / 25.4:.3g} in) aluminium 6061, {len(holes(p))} holes.  "
        f"It is the heat sink and the earth: leave it bare where parts bolt on.",
        f"Cover: {cx1 - cx0:g} x {cy1 - cy0:g} mm and {e.height + e.front:g} mm high, in two halves ({half_lower:.1f} and {half_upper:.1f} mm long) that "
        f"print front down without support.  {e.wall:g} mm walls, {e.height:g} mm inside.",
        f"Inside, from the left: a lane {e.lane:g} mm wide for the controller ({c.length:g} x {c.width:g} x {c.height:g} mm as set), a {e.channel:g} mm "
        f"channel for wires, the supply ({s.length:g} x {s.width:g} x {s.height:g} mm) with its terminals at the bottom.",
        f"The controller lies on a thermal pad under a bar on two M4 studs {2 * P.stud_dx:g} mm apart; the studs are {P.stud_length:g} mm of threaded rod.",
        f"The supply is held by four M4 x {P.supply_screw:g} screws with washers from behind the plate: they go {P.supply_screw - e.plate_thickness - WASHER:.1f} mm "
        f"into its base, which allows {s.screw_depth_max:g}.",
        f"The brake resistor has {e.resistor_gap:g} mm of air to the nearest plastic and {e.height - p.resistor.height:.1f} mm to the front of the cover.",
        f"Cables enter at the bottom: motor ({e.motor_cable:g} mm) and signals ({e.signal_cable:g} mm) on the left, mains ({e.mains_cable:g} mm) on the right.",
    ]


def hole_table(p: Params) -> list[tuple[str, int, str, str, str]]:
    """(what, how many, hole, positions from the plate's lower left corner, what goes in), grouped."""
    x0, _, y0, _ = plate_box(p)
    groups: dict[tuple[str, str, str], list[Hole]] = {}
    for h in holes(p):
        what = h.what.split(",")[0] if h.what.startswith("cover") else h.what
        groups.setdefault((what, h.label, h.screw), []).append(h)
    rows = []
    for (what, label, screw), hs in groups.items():
        where = "; ".join(f"{h.x - x0:.1f}, {h.y - y0:.1f}" for h in hs)
        rows.append((what, len(hs), label, where, screw))
    return rows
