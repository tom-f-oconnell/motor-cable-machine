"""An angle sensor for the motor, driven by a toothed belt (optional).

The axle of a hub motor is fixed: the shell turns round it.  So a magnet cannot sit on the end
of the axle the way it does on an ordinary motor.  Here a large toothed pulley is bolted to the
shell where a brake disc would go, and a belt turns a small pulley on a short shaft that passes
through the side plate.  A magnet on the outer end of that shaft faces an AS5047P sensor board.

The two pulleys are not the same size, on purpose.  This motor has 23 pairs of poles, so every
error in the measured angle counts 23 times over.  With 115 teeth on the hub and 20 on the
sensor, the sensor turns 5.75 times for each turn of the motor, and its own error counts 4
times instead of 23.  The tooth numbers are chosen so that one turn of the sensor is a whole
number of turns of the motor's field (23 x 20 / 115 = 4): then the sensor's angle gives the
field's angle from the moment of switching on, with no homing.  That whole number is the
"encoder ratio" the controller is told.

What is made: two printed pulleys, a printed housing for two small bearings, a printed cup for
the magnet, three printed spacers, and three more holes in the side plate away from the drum.
The shaft is an M5 screw that cuts its own thread in the small pulley.

Every printed part is modelled the way it prints (z up from the bed).  ``placed`` puts them,
and stand-ins for what is bought, into the cradle's frame (layout.py).  Positions along the
axle are worked out as ``u``: the distance outwards from the face a brake disc bolts to,
through the side plate.
"""

from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass

from build123d import Circle, Pos
from cad_build.geom import box, cached_part, cyl_y, cyl_z, hex_z, prism_xy, prism_xz, reframe, revolve_rz

from . import cradle, loads
from . import layout as LY
from .params import Params

# ---- belt and tooth form: 2 mm pitch "GT2" / "2GT"
PITCH = 2.0
PITCH_LINE = 0.254                       # the rim of a pulley is this far inside the belt's pitch line
TOOTH_HEIGHT = 0.75
FLANK_RADIUS, FLANK_OFFSET, TIP_RADIUS, EDGE = 1.0, 0.4, 0.555, 0.15
BELT_WIDTH, BELT_THICKNESS = 6.0, 1.38
TEETH_IN_MESH_MIN = 6.0
# ---- bought parts
HEAD_AF, HEAD_HEIGHT = 8.0, 3.5          # M5 hexagon head screw, threaded all the way (ISO 4017 / DIN 933)
SHAFT_LENGTHS = (25.0, 30.0, 35.0, 40.0, 45.0, 50.0)
SHAFT_GRIP_MIN = 5.0                     # thread in the small pulley
BUTTON_HEAD = (9.5, 2.75)                # M5 button head (ISO 7380): diameter, height
HUB_SCREW_LENGTHS = (12.0, 14.0, 16.0, 20.0)
HUB_ENGAGEMENT_MIN = 5.0
BEARING = (5.0, 16.0, 5.0)               # 625: bore, outside diameter, width
M6_TAP, M6_SLOT, M6_WASHER = 5.0, 6.6, 12.0
M6_SCREW = 16.0
WASHER = 1.6
# ---- made parts
THREAD_HOLE = 4.5                        # an M5 screw cuts its own thread in a printed hole this size
SLEEVE = (5.3, 7.0)                      # printed spacers on the shaft: bore, outside diameter
RING = (12.0, 15.9)                      # printed ring between the bearings' outer rings
PLATE_HOLE = 11.0                        # through the side plate, for the shaft and its spacer
BODY = 26.0                              # the housing is this square
BORE = 16.1                              # for the bearings
CHAMBER = 15.0                           # round the screw's head and the magnet cup
PAD = (5.5, 1.2)                         # the sensor board rests on four of these: diameter, height
BOARD_PILOT, BOARD_PILOT_DEPTH = 2.1, 8.0     # for M2.5 self-tapping screws (the board's holes are 2.6)
BOARD_THICKNESS = 1.6
BOARD_HOLE_FROM_END = 2.35               # the board's nearer row of holes, from the end away from its header
CUP_DIAMETER = 12.5
TOP_FLANGE = 0.6                         # flat rim of the small pulley's second flange
# ---- accuracy
SENSOR_INL = 0.8                         # degrees: AS5047P data sheet, magnet centred, 25 C
SENSOR_INL_DISPLACED = 1.2               # degrees: magnet 0.5 mm off centre, over temperature
SMALL_RUNOUT = 0.10                      # mm, assumed for the printed small pulley on a screw thread
TRUED_RUNOUT = 0.10                      # mm, both pulleys together, after truing the large one against a pointer
HALL_ERROR = 30.0                        # electrical degrees either way, with Hall sensors at a standstill


def _key(p: Params):
    return repr(dataclasses.asdict(p))


def pitch_diameter(teeth: int) -> float:
    return teeth * PITCH / math.pi


def belt_length(centre: float, big: float, small: float) -> float:
    """Pitch length of an open belt drive from its centre distance and the two pitch radii."""
    a = math.asin((big - small) / centre)
    return 2 * centre * math.cos(a) + math.pi * (big + small) + 2 * a * (big - small)


def centre_distance(p: Params) -> float:
    """Distance between the two shafts that makes the belt just snug."""
    n = p.encoder
    big, small = pitch_diameter(n.hub_teeth) / 2, pitch_diameter(n.sensor_teeth) / 2
    want = n.belt_teeth * PITCH
    lo, hi = big + small + 0.5, 400.0
    if belt_length(lo, big, small) > want:
        raise ValueError(f"a {n.belt_teeth}-tooth belt is too short for pulleys of {n.hub_teeth} and {n.sensor_teeth} teeth")
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if belt_length(mid, big, small) < want else (lo, mid)
    return (lo + hi) / 2


@dataclass(frozen=True)
class Plan:
    ratio: int                    # turns of the motor's field for one turn of the sensor: the controller's "encoder ratio"
    speed_up: float               # turns of the sensor for one turn of the motor
    hub_pitch: float              # pitch diameters
    small_pitch: float
    hub_outer: float              # over the teeth
    small_outer: float
    hub_flange: float             # flange diameters
    small_flange: float
    centre: float                 # between the axle and the sensor's shaft
    z_shaft: float                # height of the sensor's shaft above the base
    wrap_teeth: float             # teeth in mesh on the small pulley
    # along the axle, outwards from the face a brake disc bolts to
    hub_thickness: float
    hub_bore: float
    hub_screw: float              # length of the six M5 screws
    hub_engagement: float         # their thread in the hub
    u_hub_top: float              # top of their heads
    small_thickness: float
    u_plate_in: float
    u_plate_out: float
    sleeve: float                 # spacer from the small pulley through the plate to the first bearing
    u_bearing_a: float
    u_bearing_b: float
    u_head: float                 # under the head of the shaft screw (the outer face of the second bearing)
    shaft_screw: float            # its length
    u_shaft_end: float
    shaft_grip: float             # its thread in the small pulley
    u_magnet: float               # face of the magnet
    u_board: float                # component side of the sensor board
    housing_length: float         # foot to the top of the pads


def plan(p: Params) -> Plan:
    L, m, n, k = LY.layout(p), p.motor, p.encoder, p.cradle
    hub_pd, small_pd = pitch_diameter(n.hub_teeth), pitch_diameter(n.sensor_teeth)
    hub_od, small_od = hub_pd - 2 * PITCH_LINE, small_pd - 2 * PITCH_LINE
    centre = centre_distance(p)
    wrap = n.sensor_teeth * (math.pi - 2 * math.asin((hub_pd - small_pd) / 2 / centre)) / (2 * math.pi)
    hub_t = n.flange + n.face
    # the small pulley's second flange rises at 45 degrees from the bottom of the teeth, so that it prints
    small_root = small_od / 2 - TOOTH_HEIGHT - n.tooth_clearance
    small_fl = small_od + 2 * n.flange_height
    small_t = hub_t + (small_fl / 2 - small_root) + TOP_FLANGE
    fits = [s for s in HUB_SCREW_LENGTHS if HUB_ENGAGEMENT_MIN <= s - hub_t <= m.disc_thread_depth - 0.5]
    if not fits:
        raise ValueError(f"no standard M5 screw holds a {hub_t:g} mm pulley in threads {m.disc_thread_depth:g} mm deep")
    hub_screw = fits[-1]
    u_in = m.disc_face_to_locknut
    u_out = u_in + k.plate_thickness
    u_a = u_out
    u_b = u_a + BEARING[2] + n.bearing_gap
    u_head = u_b + BEARING[2]
    # the longest standard screw whose end stays inside the small pulley
    shafts = [s for s in SHAFT_LENGTHS if u_head - s >= 0.5 and small_t - (u_head - s) >= SHAFT_GRIP_MIN]
    if not shafts:
        raise ValueError("no standard M5 screw reaches from the bearings into the small pulley")
    shaft = shafts[-1]
    u_end = u_head - shaft
    u_mag = u_head + HEAD_HEIGHT + n.magnet_thickness
    u_board = u_mag + n.air_gap + n.chip_height
    return Plan(
        ratio=m.pole_pairs * n.sensor_teeth // n.hub_teeth, speed_up=n.hub_teeth / n.sensor_teeth,
        hub_pitch=hub_pd, small_pitch=small_pd, hub_outer=hub_od, small_outer=small_od,
        hub_flange=hub_od + 2 * n.flange_height, small_flange=small_fl, centre=centre, z_shaft=L.axle_height - centre, wrap_teeth=wrap,
        hub_thickness=hub_t, hub_bore=m.disc_boss_diameter + 2.0, hub_screw=hub_screw, hub_engagement=hub_screw - hub_t,
        u_hub_top=hub_t + BUTTON_HEAD[1], small_thickness=small_t, u_plate_in=u_in, u_plate_out=u_out,
        sleeve=u_a - small_t, u_bearing_a=u_a, u_bearing_b=u_b, u_head=u_head, shaft_screw=shaft, u_shaft_end=u_end,
        shaft_grip=small_t - u_end, u_magnet=u_mag, u_board=u_board, housing_length=u_board - u_out,
    )


# ----------------------------------------------------------------------
# tooth form
def groove(clearance: float) -> list[tuple[float, float]]:
    """One tooth space as (distance along the rim, depth below the rim), from left to right.

    It is the belt's tooth (two flanks of 1 mm radius that run into a tip of 0.555 mm radius,
    0.75 mm high) made larger all round by ``clearance``, with its edges eased.
    """
    r1, r2 = FLANK_RADIUS + clearance, TIP_RADIUS + clearance
    tip_depth = TOOTH_HEIGHT - TIP_RADIUS
    a_join = math.atan2(tip_depth, FLANK_OFFSET)                 # where a flank runs into the tip
    a_edge = math.asin(EDGE / r1)
    right = [(-FLANK_OFFSET + r1 * math.cos(a_edge) + EDGE, 0.0)]
    for i in range(4):
        a = a_edge + (a_join - a_edge) * i / 3
        right.append((-FLANK_OFFSET + r1 * math.cos(a), r1 * math.sin(a)))
    for i in range(1, 6):
        a = a_join + (math.pi / 2 - a_join) * i / 5
        right.append((r2 * math.cos(a), tip_depth + r2 * math.sin(a)))
    left = [(-x, d) for x, d in right[:-1]]                      # rim first, like the right-hand side
    return left + list(reversed(right))


def rim(teeth: int, clearance: float) -> list[tuple[float, float]]:
    """Outline of the toothed rim of a pulley, counter-clockwise."""
    r = pitch_diameter(teeth) / 2 - PITCH_LINE
    shape = groove(clearance)
    width = shape[-1][0] - shape[0][0]
    if width > 2 * math.pi * r / teeth - 0.15:
        raise ValueError("encoder.tooth_clearance leaves no land between the teeth")
    pts = []
    for i in range(teeth):
        mid = 2 * math.pi * i / teeth
        for x, d in shape:
            a = mid + x / r
            pts.append(((r - d) * math.cos(a), (r - d) * math.sin(a)))
    return pts


def _bolt_circle(p: Params) -> list[tuple[float, float]]:
    r = p.motor.disc_bolt_circle / 2
    return [(r * math.cos(math.radians(60 * i + 30)), r * math.sin(math.radians(60 * i + 30))) for i in range(6)]


# ----------------------------------------------------------------------
# printed parts, each the way it prints
@cached_part(_key)
def hub_pulley(p: Params):
    """The large pulley: flange down (that face goes on the hub), six holes, a bore over the hub's boss."""
    P, n = plan(p), p.encoder
    t = P.hub_thickness
    part = cyl_z(P.hub_flange / 2, 0.0, n.flange) + prism_xy(rim(n.hub_teeth, n.tooth_clearance), n.flange, t)
    cuts = [cyl_z(P.hub_bore / 2, -1.0, t + 1.0)]
    cuts += [cyl_z(n.hub_hole / 2, -1.0, t + 1.0, x, y) for x, y in _bolt_circle(p)]
    return part - cuts


@cached_part(_key)
def small_pulley(p: Params):
    """The small pulley: a flat flange on the bed (the side towards the motor), a sloping one on top.

    The shaft screw comes in from the top and cuts its own thread in the hole.
    """
    P, n = plan(p), p.encoder
    t, z1 = P.small_thickness, n.flange + n.face
    root = P.small_outer / 2 - TOOTH_HEIGHT - n.tooth_clearance
    part = cyl_z(P.small_flange / 2, 0.0, n.flange) + prism_xy(rim(n.sensor_teeth, n.tooth_clearance), n.flange, z1 + 0.01)
    part += revolve_rz([(0.0, z1), (root, z1), (P.small_flange / 2, t - TOP_FLANGE), (P.small_flange / 2, t), (0.0, t)])
    return part - cyl_z(THREAD_HOLE / 2, -1.0, t + 1.0)


def tube(length: float):
    """A spacer on the shaft."""
    return cyl_z(SLEEVE[1] / 2, 0.0, length) - cyl_z(SLEEVE[0] / 2, -1.0, length + 1.0)


@cached_part(_key)
def sleeve(p: Params):
    """From the small pulley, through the side plate, to the first bearing."""
    return tube(plan(p).sleeve)


@cached_part(_key)
def spacer(p: Params):
    """Between the inner rings of the two bearings."""
    return tube(p.encoder.bearing_gap)


@cached_part(_key)
def ring(p: Params):
    """Between the outer rings of the two bearings."""
    g = p.encoder.bearing_gap
    return cyl_z(RING[1] / 2, 0.0, g) - cyl_z(RING[0] / 2, -1.0, g + 1.0)


def board_holes(p: Params) -> list[tuple[float, float]]:
    """The sensor board's four holes about the middle of the sensor, in the housing's frame.

    The board's length lies along y, the way the housing slides, so that it does not cover the
    housing's two screws."""
    n = p.encoder
    return [(sx * n.board_holes_across / 2, sy * n.board_holes_along / 2) for sx in (-1, 1) for sy in (-1, 1)]


@cached_part(_key)
def housing(p: Params):
    """Bearing housing: its foot on the bed (that face goes on the side plate), the sensor's seat on top.

    x is across the side plate (the foot's two slots), y is the way it slides to tension the belt.
    Both bearings and the ring between them go in from underneath; the side plate keeps them in.
    """
    P, n = plan(p), p.encoder
    top = P.housing_length - PAD[1]
    half = n.screw_dx + 8.0
    stack = 2 * BEARING[2] + n.bearing_gap
    part = box(-BODY / 2, BODY / 2, -BODY / 2, BODY / 2, 0.0, top) + box(-half, half, -BODY / 2, BODY / 2, 0.0, n.base)
    part += [cyl_z(PAD[0] / 2, top - 0.01, top + PAD[1], x, y) for x, y in board_holes(p)]
    step = (BORE - CHAMBER) / 2
    cuts = [cyl_z(BORE / 2, -1.0, stack), cyl_z(CHAMBER / 2, stack, top + PAD[1] + 1.0)]
    # the step that stops the outer bearing is a cone, so that it prints without support
    cuts.append(revolve_rz([(0.0, stack - 0.01), (BORE / 2, stack - 0.01), (CHAMBER / 2, stack + step), (0.0, stack + step)]))
    reach = n.travel + 0.5
    for sx in (-1, 1):
        x = sx * n.screw_dx
        cuts += [box(x - M6_SLOT / 2, x + M6_SLOT / 2, -reach, reach, -1.0, n.base + 1.0)]
        cuts += [cyl_z(M6_SLOT / 2, -1.0, n.base + 1.0, x, sy * reach) for sy in (-1, 1)]
    cuts += [cyl_z(BOARD_PILOT / 2, top + PAD[1] - BOARD_PILOT_DEPTH, top + PAD[1] + 1.0, x, y) for x, y in board_holes(p)]
    return part - cuts


@cached_part(_key)
def magnet_cup(p: Params):
    """Holds the magnet on the head of the shaft screw: the magnet's hole on the bed, the socket for the head on top.

    The magnet rests on the screw's head, which is why the screw has to be stainless.
    """
    n = p.encoder
    socket = HEAD_HEIGHT - 0.2
    part = cyl_z(CUP_DIAMETER / 2, 0.0, n.magnet_thickness + socket)
    return part - [cyl_z(n.magnet_diameter / 2 + 0.05, -1.0, n.magnet_thickness + 0.01), hex_z(HEAD_AF + 0.15, n.magnet_thickness, n.magnet_thickness + socket + 1.0)]


PARTS = {"encoder_hub_pulley": hub_pulley, "encoder_small_pulley": small_pulley, "encoder_housing": housing, "encoder_magnet_cup": magnet_cup,
         "encoder_sleeve": sleeve, "encoder_spacer": spacer, "encoder_ring": ring}
NOTES = {
    "encoder_hub_pulley": "large pulley, on the hub where a brake disc would go",
    "encoder_small_pulley": "small pulley, on the sensor's shaft",
    "encoder_housing": "holds the two bearings and the sensor board",
    "encoder_magnet_cup": "magnet holder, on the head of the shaft screw",
    "encoder_sleeve": "spacer through the side plate",
    "encoder_spacer": "spacer between the bearings, on the shaft",
    "encoder_ring": "spacer between the bearings, round the outside",
}


# ----------------------------------------------------------------------
# the side plate away from the drum
def plate_holes(p: Params) -> list[tuple[float, float, float, str]]:
    """(x from the middle, height above the bottom end, diameter, what for): the three extra holes."""
    P, n = plan(p), p.encoder
    return [(-n.screw_dx, P.z_shaft, M6_TAP, "tapped M6"), (0.0, P.z_shaft, PLATE_HOLE, "shaft"), (n.screw_dx, P.z_shaft, M6_TAP, "tapped M6")]


def plate_sketch(p: Params):
    sk = cradle.plate_sketch(p)
    for x, z, d, _ in plate_holes(p):
        sk -= Pos(x, z) * Circle(d / 2)
    return sk


@cached_part(_key)
def side_plate(p: Params):
    """The side plate with the three extra holes, in the frame of ``cradle.side_plate``."""
    t = p.cradle.plate_thickness
    return cradle.side_plate(p) - [cyl_y(d / 2, -1.0, t + 1.0, x, z) for x, z, d, _ in plate_holes(p)]


def plate_features(p: Params) -> list[str]:
    P, n, k = plan(p), p.encoder, p.cradle
    h = LY.layout(p).plate_height
    return [
        "Only in the side plate away from the drum, and only if you fit the encoder.  The jig for the side plates marks all three.",
        f"One {PLATE_HOLE:g} mm hole in the middle of the width, {h - P.z_shaft:.1f} mm from the top end ({P.centre:.1f} mm below the axle).",
        f"Two {M6_TAP:g} mm holes tapped M6, level with it, {n.screw_dx:g} mm either side ({k.plate_width / 2 - n.screw_dx:.1f} mm from the long edges).",
    ]


def plate_section(p: Params) -> tuple[float, float]:
    """(bending stress in MPa across the three holes at full cord force, the same without the holes)."""
    L, k, n = LY.layout(p), p.cradle, p.encoder
    P = plan(p)
    t, w = k.plate_thickness, k.plate_width
    moment = loads.loads(p, L).plate_force_other * (L.axle_height - P.z_shaft)       # N mm
    full = t * w**3 / 12
    lost = t * PLATE_HOLE**3 / 12 + 2 * (t * M6_TAP**3 / 12 + t * M6_TAP * n.screw_dx**2)
    return moment * (w / 2) / (full - lost), moment * (w / 2) / full


# ----------------------------------------------------------------------
# accuracy
@dataclass(frozen=True)
class AngleError:
    """Errors in electrical degrees (a turn of the motor's field is 360), either way."""

    pole_pairs: int
    ratio: int
    hall_step: float              # mm of cord between two Hall edges
    per_runout: float             # for each 0.1 mm that either pulley runs out of true
    runout_as_built: float        # mm, both pulleys together, if nothing is trued
    sensor: float                 # the sensor at its data-sheet limit, magnet centred
    trued: float                  # that, with the pulleys trued
    as_built: float               # nothing trued, the magnet 0.5 mm off centre
    direct: float                 # the same sensor turning once per turn of the motor, for comparison
    hall: float

    @staticmethod
    def loss(electrical_deg: float) -> float:
        """Share of the force that is missing when the angle is this far out."""
        return 1.0 - math.cos(math.radians(electrical_deg))


def angle_error(p: Params) -> AngleError:
    """How far out the motor's field angle can be, and why.

    The motor's force goes with the cosine of this error.  Two things add up.  The sensor's own
    error counts ``ratio`` times.  A pulley that runs out of true by e turns the belt's steady
    travel into a wobble of e, which is e / (pitch radius of the large pulley) at the motor
    whichever pulley it is, and that counts ``pole_pairs`` times.  Both repeat smoothly: the
    first once or twice a turn of the sensor, the second once a turn of either pulley.
    """
    P, m, n, L = plan(p), p.motor, p.encoder, LY.layout(p)
    pp = m.pole_pairs
    per_mm = pp * math.degrees(1.0 / (P.hub_pitch / 2))
    as_built = (n.hub_hole - 5.0) / 2 + SMALL_RUNOUT
    return AngleError(
        pole_pairs=pp, ratio=P.ratio, hall_step=L.travel_per_wrap / (6 * pp), per_runout=0.1 * per_mm, runout_as_built=as_built,
        sensor=P.ratio * SENSOR_INL, trued=P.ratio * SENSOR_INL + TRUED_RUNOUT * per_mm,
        as_built=P.ratio * SENSOR_INL_DISPLACED + as_built * per_mm, direct=pp * SENSOR_INL, hall=HALL_ERROR,
    )


# ----------------------------------------------------------------------
# placed in the cradle's frame, with stand-ins for what is bought
def _outwards(part, L: LY.Layout, u: float, z: float, x: float = 0.0):
    """A part modelled about +z, its z = 0 put ``u`` out from the disc face, +z pointing away from the motor."""
    return Pos(x, L.y_disc - u, z) * reframe(part, (1, 0, 0), (0, -1, 0))


def _inwards(part, L: LY.Layout, u: float, z: float, x: float = 0.0):
    """The same, +z pointing towards the motor."""
    return Pos(x, L.y_disc - u, z) * reframe(part, (1, 0, 0), (0, 1, 0))


def bearing():
    d, o, w = BEARING
    return cyl_z(o / 2, 0.0, w) - cyl_z(d / 2, -1.0, w + 1.0)


def belt(p: Params):
    """The belt as a plain band round both pulleys, in the cradle's frame."""
    P, L, n = plan(p), LY.layout(p), p.encoder
    back = BELT_THICKNESS - TOOTH_HEIGHT
    zt, zb = L.axle_height, P.z_shaft
    lean = math.degrees(math.asin((P.hub_outer - P.small_outer) / 2 / P.centre))

    def loop(extra):
        rt, rb = P.hub_outer / 2 + extra, P.small_outer / 2 + extra
        top = [(rt * math.cos(math.radians(a)), zt + rt * math.sin(math.radians(a))) for a in _span(-lean, 180 + lean)]
        bottom = [(rb * math.cos(math.radians(a)), zb + rb * math.sin(math.radians(a))) for a in _span(180 + lean, 360 - lean)]
        return top + bottom

    mid = n.flange + n.face / 2
    y0, y1 = L.y_disc - mid - BELT_WIDTH / 2, L.y_disc - mid + BELT_WIDTH / 2
    return prism_xz(loop(back + 0.02), y0, y1) - prism_xz(loop(0.02), y0 - 1.0, y1 + 1.0)


def _span(a0: float, a1: float, step: float = 2.0) -> list[float]:
    count = max(2, int(abs(a1 - a0) / step) + 1)
    return [a0 + (a1 - a0) * i / (count - 1) for i in range(count)]


def placed(p: Params) -> list[tuple[str, object, str, bool]]:
    """(name, shape, colour, made) for the whole drive in the cradle's frame."""
    P, L, n = plan(p), LY.layout(p), p.encoder
    h, zs = L.axle_height, P.z_shaft
    out = [
        ("encoder_hub_pulley", _outwards(hub_pulley(p), L, 0.0, h), "print", True),
        ("encoder_small_pulley", _outwards(small_pulley(p), L, 0.0, zs), "print", True),
        ("encoder_sleeve", _outwards(sleeve(p), L, P.small_thickness, zs), "print", True),
        ("encoder_spacer", _outwards(spacer(p), L, P.u_bearing_a + BEARING[2], zs), "print", True),
        ("encoder_ring", _outwards(ring(p), L, P.u_bearing_a + BEARING[2], zs), "print", True),
        ("encoder_housing", _outwards(housing(p), L, P.u_plate_out, zs), "print", True),
        ("encoder_magnet_cup", _inwards(magnet_cup(p), L, P.u_magnet, zs), "print", True),
        ("encoder_belt", belt(p), "cord", False),
        ("encoder_bearing_1", _outwards(bearing(), L, P.u_bearing_a, zs), "screw", False),
        ("encoder_bearing_2", _outwards(bearing(), L, P.u_bearing_b, zs), "screw", False),
    ]
    shaft = hex_z(HEAD_AF, P.u_head, P.u_head + HEAD_HEIGHT) + cyl_z(2.45, P.u_shaft_end, P.u_head)
    out.append(("encoder_shaft", _outwards(shaft, L, 0.0, zs), "screw", False))
    magnet = cyl_z(n.magnet_diameter / 2, 0.0, n.magnet_thickness)
    out.append(("encoder_magnet", _outwards(magnet, L, P.u_magnet - n.magnet_thickness, zs), "axle", False))
    # sensor board: the package towards the magnet, the header end up, towards the axle
    y0 = -(BOARD_HOLE_FROM_END + n.board_holes_along / 2)
    board = box(-n.board_width / 2, n.board_width / 2, y0, y0 + n.board_length, 0.0, BOARD_THICKNESS)
    board += box(-2.2, 2.2, -2.5, 2.5, -n.chip_height, 0.01)
    board -= [cyl_z(1.3, -1.0, BOARD_THICKNESS + 1.0, x, y) for x, y in board_holes(p)]
    out.append(("encoder_board", _outwards(board, L, P.u_board, zs), "board", False))
    for i, (x, y) in enumerate(board_holes(p)):
        screw = cyl_z(1.2, -6.0, BOARD_THICKNESS) + cyl_z(2.25, BOARD_THICKNESS, BOARD_THICKNESS + 1.6)
        out.append((f"encoder_board_screw_{i + 1}", _outwards(Pos(x, y, 0) * screw, L, P.u_board, zs), "screw", False))
    # six button heads hold the large pulley on the hub
    for i, (x, y) in enumerate(_bolt_circle(p)):
        s = cyl_z(BUTTON_HEAD[0] / 2, P.hub_thickness, P.u_hub_top) + cyl_z(2.45, P.hub_thickness - P.hub_screw, P.hub_thickness)
        out.append((f"encoder_hub_screw_{i + 1}", _outwards(Pos(x, y, 0) * s, L, 0.0, h), "screw", False))
    # two M6 screws with washers hold the housing on the side plate
    for i, sx in enumerate((-1, 1)):
        s = cyl_z(M6_WASHER / 2, n.base, n.base + WASHER) + cyl_z(5.0, n.base + WASHER, n.base + WASHER + 6.0)
        s += cyl_z(2.95, n.base + WASHER - M6_SCREW, n.base + WASHER)
        out.append((f"encoder_housing_screw_{i + 1}", _outwards(Pos(sx * n.screw_dx, 0, 0) * s, L, P.u_plate_out, zs), "screw", False))
    return out


#: Pairs that are meant to share space: threads in the plastic or the steel they are screwed into.
THREADED = (
    ("encoder_shaft", "encoder_small_pulley"),
    ("encoder_housing_screw_1", "side_plate_other"), ("encoder_housing_screw_2", "side_plate_other"),
) + tuple((f"encoder_board_screw_{i}", "encoder_housing") for i in range(1, 5)) + tuple((f"encoder_hub_screw_{i}", "motor") for i in range(1, 7))


# ----------------------------------------------------------------------
# what to buy and what to tell the reader
def hardware(p: Params) -> list[tuple[str, int, str]]:
    P, n = plan(p), p.encoder
    return [
        ("ams AS5047P adapter board, AS5047P-TS_EK_AB (comes with a 6 x 2.5 mm magnet)", 1, "the angle sensor"),
        (f"Closed timing belt, 2 mm pitch (GT2 / 2GT), 6 mm wide, {n.belt_teeth} teeth ({n.belt_teeth * PITCH:g} mm)", 1, "hub to sensor shaft"),
        ("Ball bearing 625ZZ (5 x 16 x 5 mm)", 2, "the sensor's shaft"),
        (f"M5 x {P.shaft_screw:g} hexagon head screw, threaded all the way, stainless (A2)", 1, "the shaft; stainless because the magnet sits on its head"),
        (f"M5 x {P.hub_screw:g} button head screw (ISO 7380)", 6, "large pulley to hub, with thread-locking fluid, 2 N m"),
        (f"M6 x {M6_SCREW:g} socket head cap screw with washer", 2, "housing to side plate"),
        ("M2.5 x 8 self-tapping screw for plastic", 4, "sensor board to housing"),
        ("Six-core screened cable, about 0.14 mm2", 1, "sensor to controller, no longer than it has to be"),
    ]


FMW = "https://www.fmwfasteners.com"
# Where the parts for the default parameters were found, by the start of the item's name in hardware().
# Read from the sellers' pages on 28 December 2026, some of them stored copies a few weeks old.
SHOPS = (
    ("ams AS5047P adapter board", "[Digi-Key](https://www.digikey.com/en/products/detail/ams-osram-usa-inc/AS5047P-ADAPTERBOARD/5452344), $19.40; being discontinued"),
    ("Closed timing belt, 2 mm pitch (GT2 / 2GT), 6 mm wide, 140 teeth",
     "[goBILDA](https://www.gobilda.com/2mm-pitch-gt2-timing-belt-6mm-width-280mm-pitch-length-140-tooth/), $4.89"),
    ("Ball bearing 625ZZ", "[VXB](https://vxb.com/products/625zz-ball-bearing), $9.99; check how many that buys"),
    ("M5 x 35 hexagon head screw", f"[FMW]({FMW}/products/m5-0-80-x-35-hex-cap-screw-din-933-a2-18-8-stainless-steel), $0.64"),
    ("M5 x 16 button head screw", f"[FMW]({FMW}/products/m5-0-80-x-16-button-socket-cap-screw-iso-7380-18-8-a2-stainless-steel-metric), $0.33 each"),
    ("M6 x 16 socket head cap screw",
     f"[FMW]({FMW}/collections/m6-1-00-socket-cap-screws-din-912-18-8-stainless-steel-a2/products/m6-1-00-x-16-socket-cap-screw-din-912-18-8-a2-stainless-steel), "
     "$0.49 each; any M6 washer"),
    ("M2.5 x 8 self-tapping screw", "[Harfington](https://www.harfington.com/products/p-1110432), $9.20 for 100"),
    ("Six-core screened cable", "[McMaster-Carr](https://www.mcmaster.com/products/shielded-multiconductor-cable/), 26 AWG with 6 wires, from 1 ft; price not shown"),
)


def where_to_buy(item: str) -> str:
    """A shop and price for an item of hardware(), or "" if other parameters made it a size that was not looked up."""
    return next((shop for start, shop in SHOPS if item.startswith(start)), "")


def facts(p: Params) -> list[str]:
    P, m, n, k = plan(p), p.motor, p.encoder, p.cradle
    e = angle_error(p)
    hole, plain = plate_section(p)
    pc = lambda deg: 100 * e.loss(deg)   # noqa: E731
    return [
        f"Pulleys: {n.hub_teeth} teeth on the hub ({P.hub_pitch:.2f} mm pitch diameter, {P.hub_outer:.2f} mm over the teeth) and {n.sensor_teeth} on the sensor's "
        f"shaft ({P.small_pitch:.2f} and {P.small_outer:.2f} mm), {P.wrap_teeth:.1f} of them in mesh.  Belt: {n.belt_teeth} teeth ({n.belt_teeth * PITCH:g} mm).",
        f"The sensor turns {P.speed_up:g} times for each turn of the motor.  One turn of the sensor is {P.ratio} turns of the motor's field: "
        f"set the controller's encoder ratio to {P.ratio}.",
        f"The sensor's shaft is {P.centre:.1f} mm below the axle, {P.z_shaft:.1f} mm above the base, and slides {n.travel:g} mm either way to tension the belt.",
        f"Room beside the hub: {m.disc_face_to_locknut:g} mm from the disc face to the side plate.  The large pulley and its screw heads take "
        f"{P.u_hub_top:.2f} mm, the small pulley {P.small_thickness:.2f} mm; nothing reaches past the disc face towards the motor.",
        f"Large pulley: M5 x {P.hub_screw:g} screws, {P.hub_engagement:g} mm of thread in holes {m.disc_thread_depth:g} mm deep.  "
        f"Shaft: M5 x {P.shaft_screw:g}, {P.shaft_grip:.1f} mm of thread in the small pulley.",
        f"The sensor board's back is {P.housing_length + BOARD_THICKNESS:.1f} mm off the side plate; the foot reaches {k.foot_leg:g} mm.  "
        f"Magnet to sensor: {n.air_gap:g} mm (0.5 to 3 mm allowed).",
        f"Side plate across the three holes: {hole:.1f} MPa in bending at full cord force ({plain:.1f} MPa without the holes; the steel yields at {loads.STEEL_YIELD:g}).",
        f"Angle error, in electrical degrees (the motor has {e.pole_pairs} pairs of poles, so a degree at the wheel is {e.pole_pairs} of them).  "
        f"Hall sensors alone: up to {e.hall:g} at a standstill, {pc(e.hall):.0f} % of the force missing, in steps {e.hall_step:.1f} mm of cord long.",
        f"This drive: the sensor's limit ({SENSOR_INL:g} degrees, data sheet, magnet centred) counts {P.ratio} times: {e.sensor:.1f}.  "
        f"Each 0.1 mm that either pulley runs out of true adds {e.per_runout:.1f}.",
        f"Pulleys trued to {TRUED_RUNOUT:g} mm: {e.trued:.1f} degrees, {pc(e.trued):.1f} % of the force.  Nothing trued ({e.runout_as_built:.2f} mm) and the magnet "
        f"0.5 mm off centre: {e.as_built:.1f} degrees, {pc(e.as_built):.1f} %.  (With pulleys of equal size the sensor alone would be {e.direct:.0f} degrees, {pc(e.direct):.0f} %.)",
        "These are limits, not measurements.  What is left changes smoothly over a turn instead of every two millimetres of cord.",
    ]
