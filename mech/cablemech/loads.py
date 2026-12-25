"""Forces and stresses in the drum and the mounts at the largest cord force.

Hand formulas, no CAD needed.  Every result is an estimate for sizing, with the assumptions
stated next to it; none of it has been measured.  ``margins(p)`` lists each load with the limit
it is compared against, and the tests hold the margins.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .layout import Layout, layout
from .params import Params

LBF = 4.448222

# ---- materials -----------------------------------------------------------------------------
#: name: (hoop stress allowed under repeated load in MPa, what that is based on)
DRUM_MATERIALS = {
    "6061-T6 aluminium, machined": (96.0, "fatigue strength at 5e8 cycles; yield is 276 MPa"),
    "PA12 nylon, MJF or SLS print": (12.0, "a quarter of its 48 MPa tensile strength, for creep and fatigue"),
    "PETG, filament print, solid": (9.0, "a fifth of about 45 MPa, and less if the motor warms it: it softens near 70 C"),
}
STEEL_YIELD = 250.0            # A36 / 1018 hot rolled
STEEL_BEARING = 1.5 * STEEL_YIELD
AXLE_YIELD = 355.0             # plain medium-carbon steel, not hardened: a low guess for a hub motor's axle
BOLT_SHEAR = 0.6 * 800.0       # MPa on the stress area, class 8.8 (or SAE grade 5)
STRESS_AREA = {5.0: 14.2, 6.0: 20.1, 8.0: 36.6, 10.0: 58.0}   # mm2, coarse thread
NUT_FACTOR = 0.2               # torque = factor x preload x diameter, zinc-plated threads as supplied
MU_FACE = 0.15                 # under nuts and washers, and aluminium on steel
MU_JOINT = 0.30                # bare, clean steel on steel (plate to foot)
MU_PAD = 0.15                  # printed pad or rubber on powder coat (rubber is higher)
MU_CORD = 0.06                 # Dyneema on smooth metal (0.05 to 0.08)
AXLE_NUT_TORQUE = 50.0         # N m
JOINT_BOLT_TORQUE = 24.0       # N m, M8 class 8.8
CLAMP_BOLT_TORQUE = 20.0       # N m, M10
DRUM_BOLT_TORQUE = 5.0         # N m, M5 class 8.8 or better, into the steel adapter
BEARING_HALF_SPACING = 30.0    # mm, motor bearings either side of the middle (assumed)
BEARING_SEAT_DIAMETER = 17.0   # mm, axle where the bearings sit (assumed)
#: Wood screws: reference withdrawal values of the US wood code (NDS 2018, 12.2.1), for a 5/16"
#: lag screw, in lbf per inch of thread in the main member.  They hold a safety factor already.
WITHDRAWAL_LBF_PER_INCH = {"spruce-pine-fir": 205.0, "douglas fir": 266.0}
#: Epoxy on sanded, degreased steel: lap shear strength in MPa, from typical data sheets.
EPOXY_LAP_SHEAR = {"steel-filled putty epoxy": 7.0, "structural two-part epoxy": 20.0}
EPOXY_FATIGUE_FRACTION = 0.15  # of the static strength, for a million cycles


def preload(torque_nm: float, d_mm: float) -> float:
    """Bolt tension in newtons from tightening torque."""
    return torque_nm / (NUT_FACTOR * d_mm / 1000.0)


def lame_hoop(pressure: float, r_out: float, r_in: float) -> float:
    """Largest hoop stress (at the bore, compressive) in a long ring under outside pressure."""
    return 2 * pressure * r_out**2 / (r_out**2 - r_in**2)


def flatted_modulus(d: float, flats: float) -> float:
    """Section modulus (mm3) of a round bar with two flats, bent the weak way."""
    r, a = d / 2, flats / 2
    seg = r * r * math.acos(a / r) - a * math.sqrt(r * r - a * a)          # one cut-off segment
    x_c = 2 * (r * r - a * a) ** 1.5 / (3 * seg)                           # its centroid
    inertia = math.pi * d**4 / 64 - 2 * seg * x_c**2                      # near enough: the segments are thin
    return inertia / a


@dataclass(frozen=True)
class Loads:
    force: float                  # N, cord
    torque: float                 # N m at the drum
    # drum
    drum_pressure: float          # MPa, from the wraps, on the root diameter
    drum_stress_barrel: float     # MPa, hoop, at the bore
    drum_stress_ring: float       # MPa, hoop, in the ring around the adapter
    drum_bolt_shear: float        # N per M5 screw if friction did nothing
    drum_friction_torque: float   # N m the clamped face carries before the screws see shear
    anchor_force: float           # N on the cord's eye with only the dead wraps left
    fleet_angle: float            # degrees, cord at either end of the drum, seen from the guide
    # axle and plates
    plate_force_drum: float       # N, on the drum-side plate
    plate_force_other: float
    axle_moment_locknut: float    # N m where the spacers start
    axle_moment_bearing: float    # N m at the drum-side bearing
    axle_stress_locknut: float    # MPa in the thread with flats, if the spacers carried nothing
    axle_stress_bearing: float    # MPa at the bearing seat
    axle_gapping_moment: float    # N m the clamped spacer stack carries before it opens
    flat_force: float             # N on each flat of the axle from the torque (both plates together)
    flat_pressure_peak: float     # MPa, torque shared equally by the two plates, no friction
    nut_friction_torque: float    # N m the four clamped faces carry
    plate_stress: float           # MPa, bending, at the top of the foot
    prong_stress: float           # MPa, bending of the plate beside the slot, one plate taking all torque
    # joints
    joint_moment: float           # N m on the plate-to-foot joint (drum side)
    joint_bolt_force: float       # N per M8
    joint_slip_force: float       # N per M8 that friction carries
    base_uplift: float            # N on the end fastener of a foot
    base_shear: float             # N per fastener
    epoxy_shear: float            # MPa, if the plate were only glued to the foot
    # rack
    clamp_slip_force: float       # N along the upright before the clamp slides
    clamp_bar_stress: float       # MPa in a clamp bar from tightening
    rail_stress: float            # MPa in a rail, bent by the foot it carries out beyond the upright
    clamp_moment: float           # N m the cord's distance from the upright puts on the two clamps
    clamp_twist: float            # N m about the face of the upright, the cord being off its middle


def loads(p: Params, L: Layout | None = None) -> Loads:
    L = L or layout(p)
    m, c, d, k, r = p.motor, p.cord, p.drum, p.cradle, p.rack
    T = c.force_max
    torque = T * L.pitch_radius / 1000.0

    # --- drum: every wrap presses on the barrel with T per radian of wrap
    pressure = T / (L.root_radius * d.pitch)
    s_barrel = lame_hoop(pressure, L.root_radius, d.bore / 2)
    # the ring around the adapter: it and the flange on it, as one section, carry the wraps that lie
    # over it (a ring pulled by p x r per unit length), with the thick-ring rise towards its bore
    r_rec = L.recess_diameter / 2
    over = max(0.0, L.recess_depth - d.flange_thickness)
    section = L.recess_depth * (L.root_radius - r_rec) + d.flange_thickness * (d.flange_diameter / 2 - L.root_radius)
    s_ring = pressure * L.root_radius * over / section * 2 * L.root_radius / (L.root_radius + r_rec)
    r_bc = p.adapter.bolt_circle / 2000.0
    bolt_shear = torque / (6 * r_bc) + T / 6
    friction_torque = 6 * preload(DRUM_BOLT_TORQUE, 5.0) * MU_FACE * r_bc
    anchor = T * math.exp(-MU_CORD * 2 * math.pi * c.dead_wraps)
    fleet = math.degrees(math.atan((L.y_cord_first - L.y_cord_last) / 2 / p.floor.guide_distance))

    # --- the motor as a beam on the two plates, the cord force at the middle of the groove
    t = k.plate_thickness
    y_r, y_l = L.y_plate_drum + t / 2, L.y_plate_other - t / 2
    f_r = T * (L.y_cord_mid - y_l) / (y_r - y_l)
    f_l = T - f_r
    m_lock = f_r * (y_r - L.y_lock) / 1000.0
    m_bearing = f_r * (y_r - BEARING_HALF_SPACING) / 1000.0
    d_mid = m.axle_diameter - 0.92                       # half way down an M14 x 1.5 thread
    z_flat = flatted_modulus(d_mid, m.axle_flats)
    nut_force = preload(AXLE_NUT_TORQUE, m.axle_diameter)
    do, di = k.axle_washer_diameter, m.axle_diameter + 1.0
    gapping = nut_force * (do**2 + di**2) / (8 * do) / 1000.0

    # --- torque into the slots: each flat bears over half its width, the pressure rising to the edge
    flat_w = math.sqrt(d_mid**2 - m.axle_flats**2)
    arm = 2 * flat_w / 3
    flat_force = torque * 1000.0 / arm
    flat_peak = 2 * (flat_force / 2) / (t * flat_w / 2)
    r_face = (m.axle_diameter + k.axle_washer_diameter) / 4
    nut_friction = 4 * MU_FACE * nut_force * r_face / 1000.0

    # --- side plate
    plate_moment = f_r * (L.axle_height - k.foot_leg) / 1000.0
    plate_stress = plate_moment * 1000.0 / (t * k.plate_width**2 / 6)
    prong_w = (k.plate_width - L.slot_width) / 2
    prong_stress = flat_force * (L.axle_height - L.slot_hole_z + L.slot_width / 2 + arm / 2) / (t * prong_w**2 / 6)

    # --- plate-to-foot joint.  The torque reaction turns the plates the other way from the pull on
    # the axle, so the worst case is the drum-side plate carrying its share of the pull and no torque.
    joint_moment = f_r * (L.axle_height - k.joint_height) / 1000.0
    joint_force = math.hypot(joint_moment * 1000.0 / k.joint_spacing, f_r / 2)
    joint_slip = MU_JOINT * preload(JOINT_BOLT_TORQUE, k.joint_bolt)
    uplift = f_r * L.axle_height / (2 * k.base_bolt_x_outer)
    lap_w, lap_h = k.plate_width, k.foot_leg
    polar = (lap_w * lap_h**3 + lap_h * lap_w**3) / 12
    epoxy = joint_moment * 1000.0 * math.hypot(lap_w / 2, lap_h / 2) / polar + f_r / (lap_w * lap_h)

    # --- rack clamp: four M10 bolts squeeze two bars against the upright, both faces grip
    one = preload(CLAMP_BOLT_TORQUE, k.base_bolt)
    bar_stress = one * (r.bolt_gap + k.base_bolt / 2) / (k.plate_width * t**2 / 6)
    standoff = L.cord_height - L.z_tube
    # the cord's height above the rails tips the cradle: the feet push one rail at the upright and pull
    # the other off it, the drum-side foot the hardest, on the end of the rail that overhangs the tube
    tip = f_r * L.cord_height / (2 * k.base_bolt_x_outer)
    overhang = max(L.y_base_drum - (r.offset + r.tube_width / 2), (r.offset - r.tube_width / 2) - L.y_base_other)
    rail_stress = tip * overhang / (k.plate_width * t**2 / 6)
    return Loads(
        force=T, torque=torque, drum_pressure=pressure, drum_stress_barrel=s_barrel, drum_stress_ring=s_ring,
        drum_bolt_shear=bolt_shear, drum_friction_torque=friction_torque, anchor_force=anchor, fleet_angle=fleet,
        plate_force_drum=f_r, plate_force_other=f_l, axle_moment_locknut=m_lock, axle_moment_bearing=m_bearing,
        axle_stress_locknut=m_lock * 1000.0 / z_flat,
        axle_stress_bearing=m_bearing * 1000.0 / (math.pi * BEARING_SEAT_DIAMETER**3 / 32),
        axle_gapping_moment=gapping, flat_force=flat_force, flat_pressure_peak=flat_peak, nut_friction_torque=nut_friction,
        plate_stress=plate_stress, prong_stress=prong_stress, joint_moment=joint_moment, joint_bolt_force=joint_force,
        joint_slip_force=joint_slip, base_uplift=uplift, base_shear=T / 8, epoxy_shear=epoxy,
        clamp_slip_force=2 * MU_PAD * 4 * one, clamp_bar_stress=bar_stress, rail_stress=rail_stress, clamp_moment=T * standoff / 1000.0,
        clamp_twist=T * abs(L.y_cord_mid - r.offset) / 1000.0,
    )


def drum_force_limit(p: Params, material: str, L: Layout | None = None) -> float:
    """Cord force (N) at which the drum's hoop stress reaches what the material is allowed."""
    f = loads(p, L)
    return p.cord.force_max * DRUM_MATERIALS[material][0] / max(f.drum_stress_barrel, f.drum_stress_ring)


@dataclass(frozen=True)
class Margin:
    what: str
    value: float
    limit: float
    unit: str
    note: str = ""

    @property
    def factor(self) -> float:
        return self.limit / self.value if self.value else float("inf")


def margins(p: Params, L: Layout | None = None) -> list[Margin]:
    """Each load next to what it may be; a ``factor`` above 1 is inside the limit."""
    L = L or layout(p)
    f = loads(p, L)
    k = p.cradle
    lag = WITHDRAWAL_LBF_PER_INCH["spruce-pine-fir"] * 1.5 * LBF
    return [
        Margin("drum hoop stress, aluminium", max(f.drum_stress_barrel, f.drum_stress_ring), DRUM_MATERIALS["6061-T6 aluminium, machined"][0], "MPa", "at the bore, away from the holes"),
        Margin("drum screws, shear with no friction", f.drum_bolt_shear, BOLT_SHEAR * STRESS_AREA[5.0], "N", "each of six M5"),
        Margin("drum torque by friction alone", f.torque, f.drum_friction_torque, "N m", f"screws at {DRUM_BOLT_TORQUE:g} N m"),
        Margin("cord eye with only the dead wraps left", f.anchor_force, 0.25 * p.cord.strength, "N", "a quarter of the cord's strength"),
        Margin("axle bending outside the locknut", f.axle_stress_locknut, AXLE_YIELD, "MPa", "thread with flats, spacers carrying nothing"),
        Margin("axle bending at the bearing", f.axle_stress_bearing, AXLE_YIELD, "MPa", f"{BEARING_SEAT_DIAMETER:g} mm seat assumed"),
        Margin("spacer stack staying shut", f.axle_moment_locknut, f.axle_gapping_moment, "N m", f"axle nut at {AXLE_NUT_TORQUE:g} N m"),
        Margin("slot edges under the axle flats", f.flat_pressure_peak, STEEL_BEARING, "MPa", "peak, no help from the nuts"),
        Margin("axle torque by nut friction alone", f.torque, f.nut_friction_torque, "N m", f"axle nuts at {AXLE_NUT_TORQUE:g} N m"),
        Margin("side plate bending", f.plate_stress, STEEL_YIELD, "MPa"),
        Margin("plate beside the slot", f.prong_stress, STEEL_YIELD, "MPa", "one plate taking all the torque"),
        Margin("plate-to-foot bolts, shear", f.joint_bolt_force, BOLT_SHEAR * STRESS_AREA[k.joint_bolt], "N", "each of two M8"),
        Margin("plate-to-foot joint, slip", f.joint_bolt_force, f.joint_slip_force, "N", f"bolts at {JOINT_BOLT_TORQUE:g} N m, bare clean faces"),
        Margin("floor screw, pull-out", f.base_uplift, lag, "N", '5/16" lag, 1.5" of thread in spruce; code value'),
        Margin("rack clamp, sliding", f.force, f.clamp_slip_force, "N", f"four M10 at {CLAMP_BOLT_TORQUE:g} N m"),
        Margin("rack clamp bar, bending", f.clamp_bar_stress, STEEL_YIELD, "MPa", "from tightening"),
        Margin("rack rail, bending", f.rail_stress, STEEL_YIELD, "MPa", "where it overhangs the upright"),
    ]


def report(p: Params, L: Layout | None = None) -> list[str]:
    L = L or layout(p)
    f = loads(p, L)
    out = [
        f"Cord force {f.force:.0f} N ({f.force / LBF:.0f} lbf), torque at the drum {f.torque:.1f} N m.  "
        f"The drum-side plate carries {f.plate_force_drum:.0f} N of it, the other {f.plate_force_other:.0f} N.",
        "",
        "| Load | Value | Limit | Limit / value | Note |",
        "|---|---|---|---|---|",
    ]
    for g in margins(p, L):
        out.append(f"| {g.what} | {g.value:.0f} {g.unit} | {g.limit:.0f} {g.unit} | {g.factor:.1f} | {g.note} |")
    out += ["", "| Drum material | Hoop stress allowed | Good for a cord force of | Basis |", "|---|---|---|---|"]
    for name, (allowed, note) in DRUM_MATERIALS.items():
        lim = drum_force_limit(p, name, L)
        out.append(f"| {name} | {allowed:.0f} MPa | {lim:.0f} N ({lim / LBF:.0f} lbf) | {note} |")
    glue = "; ".join(f"{name}: about {s:.0f} MPa once, {EPOXY_FATIGUE_FRACTION * s:.1f} MPa for a million pulls" for name, s in EPOXY_LAP_SHEAR.items())
    out += [
        "",
        f"- The wraps squeeze the drum with {f.drum_pressure:.1f} MPa at full force.  That makes {f.drum_stress_barrel:.0f} MPa of hoop stress at "
        f"the bore and {f.drum_stress_ring:.0f} MPa in the ring around the adapter; the screw holes raise it two to three times right at their edges.",
        f"- The axle sees {f.axle_moment_bearing:.0f} N m at the drum-side bearing and {f.axle_moment_locknut:.0f} N m where it leaves the locknut.  "
        f"The bearing seat is assumed to be {BEARING_SEAT_DIAMETER:g} mm; if the M14 thread with flats ran all the way in, the stress there "
        f"would be {f.axle_moment_bearing * 1000 / flatted_modulus(p.motor.axle_diameter - 0.92, p.motor.axle_flats):.0f} MPa.",
        f"- Glued instead of bolted, the joint between a side plate and its foot would see {f.epoxy_shear:.1f} MPa of shear at full force "
        f"({glue}).  That is why the bolts are there; epoxy in the bolted joint is a good addition.",
        f"- On a rack the cord runs {L.cord_height - L.z_tube:.0f} mm in front of the upright and {abs(L.y_cord_mid - p.rack.offset):.0f} mm off its middle: "
        f"{f.clamp_moment:.0f} N m tipping and {f.clamp_twist:.0f} N m twisting on the two clamps, both small against what their bolts hold.",
        f"- Seen from a guide {p.floor.guide_distance:.0f} mm away, the cord swings {f.fleet_angle:.1f} degrees either side as it crosses the drum "
        "(keep it under 2).",
    ]
    return out
