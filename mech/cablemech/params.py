"""User parameters, loaded from ``params.toml`` and validated.

Everything a user is expected to touch lives here.  Lengths are millimetres, forces newtons,
masses kilograms.  The values in ``[motor]`` are typical of the 48 V "1500 W" gearless rear hubs
sold under many names; they are placeholders until you have measured your own motor.  The sizes
of the bought electronics (``[supply]``, ``[controller]``, ``[resistor]``, ``[board]``) are from
their data sheets and listings.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

from cad_build.params import ParamSet, in_range


@dataclass
class Motor:
    """The hub motor, as measured.  The drum goes on the freewheel (right-hand) side."""

    #: Largest diameter of the motor shell.
    shell_diameter: float = 245.0
    #: Width of the shell at its rim (for the pictures and the clearance checks).
    shell_width: float = 70.0
    #: Over-locknut distance: outer face of one axle locknut to the other.
    old: float = 135.0
    #: Thread diameter of the axle, and the distance across its two flats.
    axle_diameter: float = 14.0
    axle_flats: float = 10.0
    #: From the shoulder that a freewheel screws up against to the outer face of the locknut on
    #: the same side.
    seat_to_locknut: float = 32.0
    #: Axle that sticks out beyond the locknut face: freewheel side, and the other side.
    stickout_drum_side: float = 37.5
    stickout_other_side: float = 37.5
    #: Length of the 1.375" x 24 tpi freewheel thread, from the shoulder outwards.
    thread_length: float = 9.0
    #: Widest thing on the axle between the freewheel thread and the frame (locknut, spacer).
    locknut_diameter: float = 26.0
    #: Disc-brake side, used only by the encoder drive.  From the face a brake disc bolts to, to
    #: the outer face of the locknut on that side; the depth of the six M5 threads (on the
    #: standard 44 mm circle); and the widest thing that stands out of that face round the axle.
    disc_face_to_locknut: float = 15.0
    disc_thread_depth: float = 8.0
    disc_bolt_circle: float = 44.0
    disc_boss_diameter: float = 30.0
    #: Pairs of magnet poles: every error in the measured angle counts this many times over.
    pole_pairs: int = 23
    #: Mass, for the report.
    mass: float = 7.8


@dataclass
class Adapter:
    """Threaded freewheel-to-disc adapter: a plate with six M5 holes on a 44 mm circle."""

    thickness: float = 8.0
    #: Circle that just contains the adapter's outline.
    outer_diameter: float = 57.0
    bolt_circle: float = 44.0


@dataclass
class Cord:
    #: 1/8" 12-strand Dyneema, taken as 3 mm, as the firmware's drum-r does (it measures 3 to 3.2 slack).
    diameter: float = 3.0
    #: Cord that can be pulled out from the parked position.
    travel: float = 2000.0
    #: Wraps that stay on the drum with all of the travel pulled out.
    dead_wraps: float = 2.0
    #: Largest cord force the machine is set up for (250 lbf).
    force_max: float = 1112.0
    #: Minimum breaking strength of the cord.
    strength: float = 10200.0


@dataclass
class Drum:
    #: Diameter at the bottom of the groove.  Force per amp and speed follow from it
    #: (model/sizing.py and the script's drum-r), so change it there too.
    root_diameter: float = 80.0
    #: Distance between neighbouring wraps.
    pitch: float = 3.6
    #: Radius and depth of the groove.  1.75 is a 3.5 mm full-radius grooving insert or ball mill.
    groove_radius: float = 1.75
    groove_depth: float = 1.0
    flange_diameter: float = 100.0
    flange_thickness: float = 2.5
    #: Hole through the middle: clears the locknut and the spacers on the axle.
    bore: float = 32.0
    #: Gap between the drum and the plane of the freewheel shoulder, and the least gap between
    #: the drum and the frame plate.
    gap_motor: float = 1.0
    gap_plate: float = 1.5


@dataclass
class Cradle:
    """Two steel plates with a slot for the axle flats, each bolted to a foot of steel angle."""

    #: Flat bar the side plates (and the rack's rails and back bars) are cut from: 1/4" x 3".
    plate_thickness: float = 6.35
    plate_width: float = 76.2
    #: Gap between the motor shell and whatever the cradle stands on.
    base_clearance: float = 12.5
    #: Plate above the axle centre.
    top_above_axle: float = 25.0
    #: Slot width minus the distance across the axle flats.
    slot_clearance: float = 0.2
    #: Angle the feet are cut from: 2" x 2" x 1/4".
    foot_leg: float = 50.8
    foot_thickness: float = 6.35
    foot_length: float = 250.0
    #: Bolts that join plate and foot (M8 or 5/16"): their spacing and height above the base.
    joint_bolt: float = 8.0
    joint_spacing: float = 50.0
    joint_height: float = 28.0
    #: Bolts or screws that hold a foot down (M10 or 3/8"), four to a foot: how far the outer
    #: two are from the middle of the foot, and all of them from its heel (the outside corner of
    #: the angle).  The inner two are as far from the side plate as the outer two are from the ends.
    base_bolt: float = 10.0
    base_bolt_x_outer: float = 105.0
    base_bolt_offset: float = 30.0
    #: M14 washers: thickness and diameter.  The spacers on the drum side are a stack of them.
    axle_washer: float = 2.5
    axle_washer_diameter: float = 28.0
    #: Height of an axle nut, and the least thread it has to hold on.
    axle_nut: float = 12.8
    nut_engagement_min: float = 11.2
    #: Keeper screw (M6 in a tapped hole) that stops the axle leaving the slot if a nut works loose.
    keeper: float = 6.0


@dataclass
class Rack:
    """The upright of a squat rack that the cradle clamps to."""

    #: Width of the face the cradle sits on, and depth of the tube behind it.  3" x 3" racks are
    #: 76.2 both; 2" x 3" racks are 50.8 wide and 76.2 deep; 2" x 2" racks are 50.8 both.
    tube_width: float = 76.2
    tube_depth: float = 76.2
    #: Where the middle of the upright is along the axle, measured from the middle of the motor
    #: towards the drum.
    offset: float = 0.0
    #: Printed pads (or rubber) between the steel and the paint of the rack.
    pad_thickness: float = 2.0
    #: Gap between a clamp bolt and the side of the tube.
    bolt_gap: float = 1.5


@dataclass
class Floor:
    """Only for the pictures and the load figures: what the feet are screwed to."""

    thickness: float = 38.0
    #: Distance from the axle to the guide pulley.
    guide_distance: float = 600.0


@dataclass
class Printer:
    bed_x: float = 250.0
    bed_y: float = 210.0
    bed_z: float = 210.0


@dataclass
class Supply:
    """The mains supply, from its data sheet (Mean Well LRS-600N2-48).  In the enclosure it lies on
    its base, fan to the front, terminal block at the bottom."""

    length: float = 225.0
    width: float = 124.0
    height: float = 41.0
    #: Four M4 holes in the base: the first pair from the terminal end, the pitch along the length,
    #: and the pitch across the width (they are centred on it).
    hole_from_end: float = 33.5
    hole_pitch_long: float = 150.0
    hole_pitch_across: float = 50.0
    #: Deepest a screw may go into those holes.
    screw_depth_max: float = 3.0
    #: Fan in the top face: from the end away from the terminals, and from the long side that the
    #: +V terminals are nearest to.
    fan_from_end: float = 50.0
    fan_from_side: float = 37.0
    fan_diameter: float = 60.0
    #: Terminal block: the AC line terminal from the long side nearest to it, and the pitch.  (The
    #: drawing puts the +V terminal at the other end level with a row of the base holes.)
    terminal_first: float = 11.0
    terminal_pitch: float = 9.5
    mass: float = 0.95


@dataclass
class Controller:
    """The ready-made motor controller: the size of its case.  Flipsky 75100 Pro V2.0 by default."""

    length: float = 103.0
    width: float = 58.0
    height: float = 27.7
    #: Where the bar that holds it down crosses the case, from the end its power leads leave:
    #: somewhere the top is flat or finned, clear of the sockets.
    bar_from_end: float = 35.0
    mass: float = 0.45


@dataclass
class Resistor:
    """The brake resistor in its aluminium housing (ARCOL HS100)."""

    #: Housing.
    length: float = 65.2
    width: float = 47.5
    height: float = 24.1
    #: Over the solder tags at the two ends.
    overall: float = 93.2
    #: The four fixing holes: pitch along the length and across the width.
    hole_pitch_long: float = 35.0
    hole_pitch_across: float = 37.0


@dataclass
class Board:
    """The clamp circuit: a 5 x 7 cm perfboard, or a circuit board with the same outline."""

    length: float = 70.0
    width: float = 50.0
    thickness: float = 1.6
    #: Tallest part above the board (the two 470 uF capacitors), longest solder tail below it.
    tallest: float = 31.5
    underside: float = 2.5


@dataclass
class Enclosure:
    """Box for the controller, the supply, the clamp and the brake resistor: an aluminium plate
    that everything bolts to, and a printed cover in two halves."""

    #: Plate: thickness (3/16"), the strip that shows beside the cover, and the ears beyond the
    #: cover at both ends, which take the mounting holes.
    plate_thickness: float = 4.76
    margin: float = 2.0
    ear: float = 30.0
    #: Cover: side walls, front, and the height inside.
    wall: float = 3.0
    front: float = 3.0
    height: float = 46.0
    #: Across the box from the left as you face it: gap, the lane with the controller, a channel
    #: for wires, [the supply], gap.
    gap_left: float = 4.0
    lane: float = 80.0
    channel: float = 14.0
    gap_right: float = 10.0
    #: Up the lane from the bottom: room for the motor cable's joints, [the controller], slack at
    #: its end, room for its power leads, [the joint block], room for wires, [the board].
    zone_junction: float = 70.0
    bay_slack: float = 6.0
    lead_room: float = 30.0
    wire_room: float = 20.0
    #: Under the supply's terminals: room for the mains cord and the DC wires.
    zone_mains: float = 55.0
    #: Air between the brake resistor and any plastic, and the strip below it for the thermostat.
    resistor_gap: float = 10.0
    thermostat_strip: float = 22.0
    #: Width of the vent slots.
    vent: float = 4.0
    #: Spacers that hold the plate off a wall.
    spacer: float = 12.0
    #: Cables that enter at the bottom: mains cord, motor cable, signal cable (diameters).
    mains_cable: float = 9.5
    motor_cable: float = 12.0
    signal_cable: float = 7.0


@dataclass
class Encoder:
    """Optional belt drive for an angle sensor (encoder.py).

    The sensor is the ams AS5047P adapter board (AS5047P-TS_EK_AB) with the 6 x 2.5 mm magnet
    it comes with.  The board's sizes are from its manual; the spacing of its holes across the
    board is scaled from the manual's drawing, so check it against the board.
    """

    #: Teeth of the pulley on the hub, of the small pulley on the sensor's shaft, and of the
    #: closed belt (2 mm pitch, "GT2" or "2GT").  One turn of the sensor has to be a whole
    #: number of turns of the motor's field: pole pairs x sensor_teeth / hub_teeth must be a
    #: whole number (23 x 20 / 115 = 4).  A 140-tooth belt is the common 280 mm one.
    hub_teeth: int = 115
    sensor_teeth: int = 20
    belt_teeth: int = 140
    #: Width of the toothed face (for a 6 mm belt), thickness of a flange, and how far it
    #: stands above the teeth.
    face: float = 7.5
    flange: float = 1.0
    flange_height: float = 1.5
    #: Added to the tooth grooves all round, for a printed pulley.
    tooth_clearance: float = 0.08
    #: Holes in the hub's pulley for the six M5 screws.
    hub_hole: float = 5.3
    #: Bearing housing: thickness of its foot, how far its two M6 screws are from the shaft,
    #: and how far it can slide either way to tension the belt.
    base: float = 8.0
    screw_dx: float = 23.0
    travel: float = 1.8
    #: Between the two bearings.
    bearing_gap: float = 8.0
    #: Between the magnet and the sensor's package (the manual allows 0.5 to 3 mm).
    air_gap: float = 1.5
    #: Sensor board: outline, hole pattern (along its length, across it), and how far the
    #: package stands off the board.
    board_length: float = 28.0
    board_width: float = 22.0
    board_holes_along: float = 11.0
    board_holes_across: float = 17.0
    chip_height: float = 1.0
    magnet_diameter: float = 6.0
    magnet_thickness: float = 2.5


@dataclass
class Params(ParamSet):
    motor: Motor = field(default_factory=Motor)
    adapter: Adapter = field(default_factory=Adapter)
    cord: Cord = field(default_factory=Cord)
    drum: Drum = field(default_factory=Drum)
    cradle: Cradle = field(default_factory=Cradle)
    rack: Rack = field(default_factory=Rack)
    floor: Floor = field(default_factory=Floor)
    printer: Printer = field(default_factory=Printer)
    supply: Supply = field(default_factory=Supply)
    controller: Controller = field(default_factory=Controller)
    resistor: Resistor = field(default_factory=Resistor)
    board: Board = field(default_factory=Board)
    enclosure: Enclosure = field(default_factory=Enclosure)
    encoder: Encoder = field(default_factory=Encoder)

    def validate(self):
        m, a, d, c, k, r = self.motor, self.adapter, self.drum, self.cord, self.cradle, self.rack
        in_range("motor.shell_diameter", m.shell_diameter, 150.0, 320.0)
        in_range("motor.old", m.old, 100.0, 200.0)
        in_range("motor.axle_diameter", m.axle_diameter, 12.0, 16.0)
        in_range("motor.axle_flats", m.axle_flats, 8.0, m.axle_diameter - 1.0)
        in_range("motor.seat_to_locknut", m.seat_to_locknut, 15.0, 60.0)
        in_range("motor.stickout_drum_side", m.stickout_drum_side, 15.0, 80.0)
        in_range("motor.stickout_other_side", m.stickout_other_side, 15.0, 80.0)
        in_range("motor.thread_length", m.thread_length, 5.0, 20.0)
        in_range("adapter.thickness", a.thickness, 4.0, 15.0)
        in_range("cord.diameter", c.diameter, 2.0, 6.0)
        in_range("cord.travel", c.travel, 300.0, 4000.0)
        in_range("cord.dead_wraps", c.dead_wraps, 2.0, 6.0)
        in_range("drum.root_diameter", d.root_diameter, a.outer_diameter + 15.0, 120.0)
        in_range("drum.groove_radius", d.groove_radius, 0.52 * c.diameter, 0.75 * c.diameter)
        in_range("drum.groove_depth", d.groove_depth, 0.25 * c.diameter, 0.5 * c.diameter)
        chord = 2 * math.sqrt(d.groove_radius**2 - (d.groove_radius - d.groove_depth) ** 2)
        in_range("drum.pitch", d.pitch, max(1.06 * c.diameter, chord + 0.3), 2.0 * c.diameter)
        in_range("drum.flange_diameter", d.flange_diameter, d.root_diameter + 4 * c.diameter, d.root_diameter + 40.0)
        in_range("drum.flange_thickness", d.flange_thickness, 2.0, 8.0)
        in_range("drum.bore", d.bore, max(k.axle_washer_diameter, m.locknut_diameter) + 2.0, a.bolt_circle - 9.0 - 2.4)
        in_range("cradle.plate_thickness", k.plate_thickness, 4.5, 10.0)
        in_range("cradle.plate_width", k.plate_width, 60.0, 120.0)
        in_range("cradle.base_clearance", k.base_clearance, 8.0, 60.0)
        in_range("cradle.top_above_axle", k.top_above_axle, 24.0, 60.0)
        in_range("cradle.joint_spacing", k.joint_spacing, 30.0, k.plate_width - 3 * k.joint_bolt)
        in_range("cradle.joint_height", k.joint_height, k.foot_thickness + 16.0, k.foot_leg - 1.5 * k.joint_bolt)
        in_range("cradle.base_bolt_offset", k.base_bolt_offset, k.foot_thickness + 18.0, k.foot_leg - 12.0)
        in_range("cradle.foot_length", k.foot_length, 2 * k.base_bolt_x_outer + 30.0, 400.0)
        in_range("cradle.base_bolt_x_outer", k.base_bolt_x_outer, k.plate_width / 2 + 0.25 * (k.foot_length - k.plate_width) + 15.0, k.foot_length / 2 - 15.0)
        in_range("rack.tube_width", r.tube_width, 40.0, 90.0)
        in_range("rack.tube_depth", r.tube_depth, 40.0, 110.0)
        in_range("rack.offset", r.offset, -15.0, 15.0)
        self._validate_enclosure()
        self._validate_encoder()
        return self

    def _validate_enclosure(self):
        e, s, c, r, b = self.enclosure, self.supply, self.controller, self.resistor, self.board
        in_range("supply.length", s.length, 120.0, 300.0)
        in_range("supply.width", s.width, 80.0, 160.0)
        in_range("supply.height", s.height, 25.0, 65.0)
        in_range("supply.hole_pitch_across", s.hole_pitch_across, 20.0, s.width - 20.0)
        in_range("supply.hole_from_end", s.hole_from_end, 8.0, s.length - s.hole_pitch_long - 8.0)
        in_range("supply.screw_depth_max", s.screw_depth_max, 2.0, 8.0)
        in_range("supply.fan_from_side", s.fan_from_side, s.fan_diameter / 2 + 4.0, s.width - s.fan_diameter / 2 - 4.0)
        in_range("supply.fan_from_end", s.fan_from_end, s.fan_diameter / 2 + 4.0, s.length / 2)
        in_range("controller.length", c.length, 60.0, 160.0)
        in_range("controller.width", c.width, 35.0, e.lane - 22.0)
        in_range("controller.height", c.height, 15.0, e.height - 13.0)
        in_range("controller.bar_from_end", c.bar_from_end, 12.0, c.length - 12.0)
        in_range("resistor.overall", r.overall, r.length + 10.0, s.width + e.gap_right - 2 * e.resistor_gap)
        in_range("resistor.hole_pitch_long", r.hole_pitch_long, 15.0, r.length - 12.0)
        in_range("resistor.hole_pitch_across", r.hole_pitch_across, 15.0, r.width - 8.0)
        in_range("resistor.height", r.height, 10.0, e.height - e.resistor_gap)
        in_range("board.length", b.length, 40.0, 100.0)
        in_range("board.width", b.width, 30.0, e.lane - 22.0)
        in_range("board.tallest", b.tallest, 10.0, e.height - 8.5 - b.thickness - b.underside)
        in_range("enclosure.plate_thickness", e.plate_thickness, 3.0, 6.5)
        in_range("enclosure.margin", e.margin, 0.0, 10.0)
        in_range("enclosure.ear", e.ear, 30.0, 60.0)
        in_range("enclosure.wall", e.wall, 2.4, 4.0)
        in_range("enclosure.front", e.front, 2.0, 4.0)
        in_range("enclosure.height", e.height, s.height + 4.0, 70.0)
        in_range("enclosure.gap_left", e.gap_left, 3.0, 20.0)
        in_range("enclosure.gap_right", e.gap_right, 9.5, 25.0)
        in_range("enclosure.lane", e.lane, 70.0, 110.0)
        in_range("enclosure.channel", e.channel, 12.0, 30.0)
        in_range("enclosure.zone_junction", e.zone_junction, 45.0, 120.0)
        in_range("enclosure.bay_slack", e.bay_slack, 2.0, 40.0)
        in_range("enclosure.lead_room", e.lead_room, 25.0, 80.0)
        in_range("enclosure.wire_room", e.wire_room, 15.0, 60.0)
        in_range("enclosure.zone_mains", e.zone_mains, 40.0, 90.0)
        in_range("enclosure.resistor_gap", e.resistor_gap, 8.0, 25.0)
        in_range("enclosure.thermostat_strip", e.thermostat_strip, 20.0, 40.0)
        in_range("enclosure.vent", e.vent, 3.0, 6.0)
        in_range("enclosure.spacer", e.spacer, 8.0, 30.0)
        in_range("enclosure.mains_cable", e.mains_cable, 6.0, 12.0)
        in_range("enclosure.motor_cable", e.motor_cable, 6.0, 16.0)
        in_range("enclosure.signal_cable", e.signal_cable, 3.0, 9.0)

    def _validate_encoder(self):
        m, n, k = self.motor, self.encoder, self.cradle
        in_range("motor.disc_face_to_locknut", m.disc_face_to_locknut, 8.0, m.old / 2 - m.shell_width / 2 - 2.0)
        in_range("motor.disc_thread_depth", m.disc_thread_depth, 5.0, 15.0)
        in_range("motor.disc_bolt_circle", m.disc_bolt_circle, 40.0, 50.0)
        in_range("motor.disc_boss_diameter", m.disc_boss_diameter, m.axle_diameter + 2.0, m.disc_bolt_circle - n.hub_hole - 6.0)
        in_range("motor.pole_pairs", m.pole_pairs, 4, 40)
        in_range("encoder.hub_teeth", n.hub_teeth, 88, 190)
        in_range("encoder.sensor_teeth", n.sensor_teeth, 16, 40)
        in_range("encoder.belt_teeth", n.belt_teeth, (n.hub_teeth + n.sensor_teeth) // 2 + 30, 400)
        if (m.pole_pairs * n.sensor_teeth) % n.hub_teeth:
            raise ValueError(
                f"encoder: {m.pole_pairs} pole pairs x {n.sensor_teeth} teeth / {n.hub_teeth} teeth is not a whole number, so the sensor "
                "would lose the motor's angle every time it passed zero; use a hub pulley whose teeth divide evenly")
        in_range("encoder.face", n.face, 6.5, 12.0)
        in_range("encoder.flange", n.flange, 0.8, 2.0)
        in_range("encoder.flange_height", n.flange_height, 1.0, 3.0)
        in_range("encoder.tooth_clearance", n.tooth_clearance, 0.0, 0.15)
        in_range("encoder.hub_hole", n.hub_hole, 5.1, 5.6)
        in_range("encoder.base", n.base, 6.0, 12.0)
        in_range("encoder.screw_dx", n.screw_dx, 21.0, k.plate_width / 2 - 9.0)
        in_range("encoder.travel", n.travel, 1.0, 1.8)
        in_range("encoder.bearing_gap", n.bearing_gap, 5.0, 16.0)
        in_range("encoder.air_gap", n.air_gap, 1.0, 2.5)
        in_range("encoder.board_holes_along", n.board_holes_along, 8.0, 16.0)
        in_range("encoder.board_holes_across", n.board_holes_across, 12.0, 20.0)
        in_range("encoder.chip_height", n.chip_height, 0.8, 1.4)


def load(path: str | Path | None = None, overrides=None) -> Params:
    return Params.load(path, overrides)
