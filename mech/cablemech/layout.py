"""Dimensions that follow from the parameters, worked out once and used by every part.

Frame of the assembly, for both bases:

    x   along the cord: the cord leaves the drum on the side nearest the base, towards +x
    y   along the axle, 0 at the middle of the motor, the drum (freewheel) side is +y
    z   up from the surface the feet stand on (the floor, or the rails of the rack clamp)

Seen from the drum side the cord pulls the drum clockwise, which is the direction that tightens
the right-hand thread of the adapter (the way a chain pulls a freewheel).  The axle slots open
towards +z, so neither the cord nor gravity (on the floor or on an upright) pulls the axle along
them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .params import Params

M5_LENGTHS = (25.0, 30.0, 35.0, 40.0, 45.0, 50.0, 55.0, 60.0)
M5_CLEARANCE = 5.3
M5_HEAD_HEIGHT = 5.0
M5_CBORE = 9.0                               # for an 8.5 mm socket head; leaves a wall to the bore
FREEWHEEL_THREAD_DIAMETER = 34.925           # 1.375" x 24 tpi
ANCHOR_SCREW = 6.0                           # M6 button head holds the cord's eye
ANCHOR_TAP_DRILL = 5.0
ANCHOR_HEAD_DIAMETER, ANCHOR_HEAD_HEIGHT = 10.5, 3.3
ANCHOR_POCKET = 14.0
ANCHOR_THREAD_DEPTH = 12.0
GROOVE_END_GAP = 0.3                         # between a flange and the cord beside it
JOINT_HOLE = 9.0                             # M8 or 5/16"
BASE_HOLE = 11.0                             # M10 or 3/8"
KEEPER_TAP_DRILL = 5.0                       # M6
KEEPER_HEAD = 12.0                           # washer under the keeper screw's head
EDGE = 16.0                                  # from the middle of an 11 mm hole to the end of a bar


@dataclass(frozen=True)
class Layout:
    # ---- drum (its own frame: z along the axis, 0 at the motor end)
    root_radius: float
    pitch_radius: float           # to the middle of the cord
    crest_radius: float           # top of the land between grooves
    wraps: float                  # dead wraps and travel
    helix_length: float           # wraps x pitch
    groove_zone: float            # between the flanges
    drum_length: float
    recess_diameter: float        # pocket that the adapter sits in
    recess_depth: float
    relief_diameter: float        # clears the end of the motor's freewheel thread
    relief_depth: float
    bolt_length: float            # M5 socket head cap screws into the adapter
    cbore_depth: float
    bolt_engagement: float
    anchor_radius: float          # of the pocket for the cord's eye, from the axis
    anchor_pocket_depth: float
    z_groove_first: float         # middle of the wrap next to the anchor (outer end)
    z_groove_last: float          # middle of the last wrap with the cord all in
    # ---- along the axle
    y_seat: float                 # shoulder the adapter screws up against
    y_lock: float                 # outer face of the drum-side locknut
    y_drum0: float                # drum, motor end
    y_drum1: float                # drum, outer end
    spacer_washers: int           # between the locknut and the drum-side plate
    spacer: float
    gap_plate: float              # between the drum and the plate, as it comes out
    y_plate_drum: float           # inner face of the drum-side plate
    y_plate_other: float          # inner face of the other plate (negative)
    y_end_drum: float             # axle ends
    y_end_other: float
    y_disc: float                 # face a brake disc bolts to, on the other side (negative)
    nut_engagement_drum: float    # thread left for the axle nuts
    nut_engagement_other: float
    y_cord_first: float
    y_cord_last: float
    # ---- side plates and feet
    axle_height: float
    plate_height: float
    slot_width: float
    slot_hole_z: float            # middle of the hole that ends the slot
    keeper_x: float               # keeper screw, from the middle of the plate
    keeper_z: float
    cord_height: float            # of the cord as it leaves the drum
    y_heel_drum: float            # outside corner of each foot
    y_heel_other: float
    y_base_drum: float            # line of the holes that hold each foot down
    y_base_other: float
    base_x_inner: float           # the inner two of them, from the middle of the foot
    # ---- rack clamp
    rail_y0: float
    rail_y1: float
    clamp_y0: float               # clamp bolts, either side of the upright
    clamp_y1: float
    back_bar_length: float
    clamp_bolt_length: float
    z_tube: float                 # face of the upright (negative: below the rails)

    @property
    def y_cord_mid(self) -> float:
        return (self.y_cord_first + self.y_cord_last) / 2

    @property
    def plate_gap(self) -> float:
        """Between the inner faces of the two side plates."""
        return self.y_plate_drum - self.y_plate_other

    @property
    def travel_per_wrap(self) -> float:
        return 2 * math.pi * self.pitch_radius

    @property
    def rail_length(self) -> float:
        return self.rail_y1 - self.rail_y0


def drum_length_for(p: Params, wraps: float) -> float:
    return wraps * p.drum.pitch + p.cord.diameter + 2 * GROOVE_END_GAP + 2 * p.drum.flange_thickness


def layout(p: Params) -> Layout:
    m, a, c, d, k, r = p.motor, p.adapter, p.cord, p.drum, p.cradle, p.rack
    root_r = d.root_diameter / 2
    pitch_r = root_r + c.diameter / 2
    wraps = c.dead_wraps + c.travel / (2 * math.pi * pitch_r)
    helix = wraps * d.pitch
    zone = helix + c.diameter + 2 * GROOVE_END_GAP
    length = zone + 2 * d.flange_thickness

    recess_depth = a.thickness - d.gap_motor
    recess_d = a.outer_diameter + 3.0
    relief_depth = max(0.0, m.thread_length - a.thickness) + 2.0
    relief_d = FREEWHEEL_THREAD_DIAMETER + 2.0

    # M5 screws from the outer end, through the drum, into the adapter's threaded holes.  Shortest
    # standard length that leaves the head below the end face with about 1.3 diameters of thread.
    target = min(a.thickness - 1.5, 6.5)
    bolt = None
    for lb in M5_LENGTHS:
        cbore = length - recess_depth - lb + target
        if M5_HEAD_HEIGHT + 0.5 <= cbore <= 10.5:
            bolt = (lb, cbore, target)
            break
    if bolt is None:
        raise ValueError(f"no standard M5 screw fits a drum {length:.1f} mm long on a {a.thickness:g} mm adapter")

    y_lock = m.old / 2
    y_seat = y_lock - m.seat_to_locknut
    y0 = y_seat + d.gap_motor
    y1 = y0 + length
    n_spacer = max(0, math.ceil((y1 + d.gap_plate - y_lock) / k.axle_washer - 1e-9))
    spacer = n_spacer * k.axle_washer
    y_plate = y_lock + spacer
    y_end = y_lock + m.stickout_drum_side
    held = y_plate + k.plate_thickness + k.axle_washer
    other_held = y_lock + k.plate_thickness + k.axle_washer
    z_first = length - d.flange_thickness - GROOVE_END_GAP - c.diameter / 2

    axle_h = m.shell_diameter / 2 + k.base_clearance
    slot_w = m.axle_flats + k.slot_clearance
    # the hole that ends the slot is as wide as the slot; the axle's corners rest on it
    drop = math.sqrt((m.axle_diameter / 2) ** 2 - (m.axle_flats / 2) ** 2) - math.sqrt((slot_w / 2) ** 2 - (m.axle_flats / 2) ** 2)
    # keeper screw: its washer stands just clear of the washer under the axle nut
    keeper_x = slot_w / 2 + 3.5 + KEEPER_TAP_DRILL / 2
    reach = k.axle_washer_diameter / 2 + KEEPER_HEAD / 2 + 0.5
    keeper_z = axle_h + math.sqrt(reach**2 - keeper_x**2)

    t = k.plate_thickness
    y_heel_d, y_heel_o = y_plate + t, -y_lock - t
    y_base_d, y_base_o = y_heel_d + k.base_bolt_offset, y_heel_o - k.base_bolt_offset
    half = r.tube_width / 2 + r.bolt_gap + k.base_bolt / 2
    back = math.ceil(2 * half + 2 * EDGE)
    stack = t + r.pad_thickness + r.tube_depth + r.pad_thickness + t
    clamp_len = next((s for s in range(60, 201, 10) if s >= stack + 2 * 2.0 + 8.4 + 2.0), 200)
    return Layout(
        root_radius=root_r, pitch_radius=pitch_r, crest_radius=root_r + d.groove_depth, wraps=wraps,
        helix_length=helix, groove_zone=zone, drum_length=length,
        recess_diameter=recess_d, recess_depth=recess_depth, relief_diameter=relief_d, relief_depth=relief_depth,
        bolt_length=bolt[0], cbore_depth=bolt[1], bolt_engagement=bolt[2],
        anchor_radius=root_r - 4.5, anchor_pocket_depth=ANCHOR_HEAD_HEIGHT + c.diameter + 0.5,
        z_groove_first=z_first, z_groove_last=z_first - helix,
        y_seat=y_seat, y_lock=y_lock, y_drum0=y0, y_drum1=y1, spacer_washers=n_spacer, spacer=spacer,
        gap_plate=y_plate - y1, y_plate_drum=y_plate,
        y_plate_other=-y_lock, y_end_drum=y_end, y_end_other=-(y_lock + m.stickout_other_side), y_disc=-(y_lock - m.disc_face_to_locknut),
        nut_engagement_drum=min(k.axle_nut, y_end - held),
        nut_engagement_other=min(k.axle_nut, y_lock + m.stickout_other_side - other_held),
        y_cord_first=y0 + z_first, y_cord_last=y0 + z_first - helix,
        axle_height=axle_h, plate_height=axle_h + k.top_above_axle, slot_width=slot_w, slot_hole_z=axle_h - drop,
        keeper_x=keeper_x, keeper_z=keeper_z, cord_height=axle_h - pitch_r,
        y_heel_drum=y_heel_d, y_heel_other=y_heel_o, y_base_drum=y_base_d, y_base_other=y_base_o,
        base_x_inner=k.plate_width / 2 + (k.foot_length / 2 - k.base_bolt_x_outer),
        rail_y0=math.floor(y_base_o - EDGE), rail_y1=math.ceil(y_base_d + EDGE),
        clamp_y0=r.offset - half, clamp_y1=r.offset + half, back_bar_length=back, clamp_bolt_length=float(clamp_len),
        z_tube=-(t + r.pad_thickness),
    )


def room(p: Params) -> float:
    """Length of axle the drum side has, from the freewheel shoulder to the end of the axle."""
    return p.motor.seat_to_locknut + p.motor.stickout_drum_side


def longest_travel(p: Params, room_mm: float | None = None, dead_wraps: float | None = None) -> float:
    """Cord travel of the longest drum that still leaves the axle nut enough thread.

    ``room_mm`` is the length from the freewheel shoulder to the end of the axle (default: as
    the parameters have it).  The spacers are whole washers, so the answer moves in steps.
    """
    c, d, k = p.cord, p.drum, p.cradle
    dead = c.dead_wraps if dead_wraps is None else dead_wraps
    have = room(p) if room_mm is None else room_mm
    lock = p.motor.seat_to_locknut
    # the plate's inner face may be at most this far from the shoulder
    plate_max = have - (k.plate_thickness + k.axle_washer + k.nut_engagement_min)
    n = math.floor((plate_max - lock) / k.axle_washer + 1e-9)
    if n < 0:
        return 0.0
    length = lock + n * k.axle_washer - d.gap_plate - d.gap_motor
    wraps = (length - c.diameter - 2 * GROOVE_END_GAP - 2 * d.flange_thickness) / d.pitch
    return max(0.0, wraps - dead) * 2 * math.pi * (d.root_diameter / 2 + c.diameter / 2)
