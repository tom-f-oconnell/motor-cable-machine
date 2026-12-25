"""User parameters, loaded from ``params.toml`` and validated.

Everything a user is expected to touch lives here.  Lengths are millimetres, forces newtons,
masses kilograms.  The values in ``[motor]`` are typical of the 48 V "1500 W" gearless rear hubs
sold under many names; they are placeholders until you have measured your own motor.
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
class Params(ParamSet):
    motor: Motor = field(default_factory=Motor)
    adapter: Adapter = field(default_factory=Adapter)
    cord: Cord = field(default_factory=Cord)
    drum: Drum = field(default_factory=Drum)
    cradle: Cradle = field(default_factory=Cradle)
    rack: Rack = field(default_factory=Rack)
    floor: Floor = field(default_factory=Floor)
    printer: Printer = field(default_factory=Printer)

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
        return self


def load(path: str | Path | None = None, overrides=None) -> Params:
    return Params.load(path, overrides)
