"""What to buy: screws and washers, and the lengths of steel, as they follow from the parameters."""

from __future__ import annotations

import math

from . import electronics as X
from . import enclosure as E
from . import encoder as N
from . import layout as LY
from .params import Params

SAW = 3.0     # lost to each saw cut and to squaring an end


def _bolt_length(grip: float, d: float, step: float = 5.0) -> float:
    """Shortest standard length that takes a washer each side and a nut."""
    need = grip + 2 * 0.2 * d + 0.85 * d + 1.5
    return math.ceil(need / step) * step


def hardware(p: Params) -> list[tuple[str, int, str]]:
    """(item, how many, what for), for the drum and the cradle."""
    L, k = LY.layout(p), p.cradle
    t = k.plate_thickness
    joint = _bolt_length(t + k.foot_thickness, k.joint_bolt)
    return [
        ("Threaded disc adapter, 1.375\" x 24 tpi freewheel thread to six M5 holes on a 44 mm circle", 1, "puts a bolt circle on the motor"),
        (f"M5 x {L.bolt_length:g} socket head cap screw, class 12.9 (or 8.8)", 6, f"drum to adapter, {loads_torque('drum')}"),
        ("M6 x 12 button head screw", 1, "holds the cord's spliced eye in the drum"),
        (f"M14 plain washer, {k.axle_washer_diameter:g} mm across, {k.axle_washer:g} mm thick", L.spacer_washers + 2,
         f"{L.spacer_washers} as the spacer inside the drum, one under each axle nut (use the motor's own if they are that thick)"),
        ("M6 x 8 screw with a 12 mm washer", 2, "keeper screws in the side plates"),
        (f"M8 x {joint:g} bolt, class 8.8, with nut and two washers (or 5/16\"-18 x {math.ceil(joint / 25.4 * 4) / 4:g}\", grade 5)", 4, f"side plates to feet, {loads_torque('joint')}"),
    ]


def hardware_floor(p: Params) -> list[tuple[str, int, str]]:
    return [("3/8\" x 2-1/2\" lag screw with washer (or 5/16\")", 8, "feet to the floor: at least 38 mm (1.5\") of thread in solid wood")]


def hardware_rack(p: Params) -> list[tuple[str, int, str]]:
    L, k = LY.layout(p), p.cradle
    short = _bolt_length(k.foot_thickness + k.plate_thickness, k.base_bolt)
    return [
        (f"M10 x {L.clamp_bolt_length:g} bolt, class 8.8, with nut and two washers (or 3/8\"-16 x {math.ceil(L.clamp_bolt_length / 25.4 * 2) / 2:g}\")", 4,
         f"clamp bolts beside the upright, {loads_torque('clamp')}"),
        (f"M10 x {short:g} bolt with nut and two washers (or 3/8\"-16 x {math.ceil(short / 25.4 * 4) / 4:g}\")", 4, "feet to rails"),
        ("Rack pin or bolt that fits the upright's holes", 1, "a stop beyond the clamp, on the side the cord pulls it towards"),
    ]


def hardware_encoder(p: Params) -> list[tuple[str, int, str]]:
    """What the optional encoder drive takes."""
    return N.hardware(p)


def loads_torque(which: str) -> str:
    from . import loads

    value = {"drum": loads.DRUM_BOLT_TORQUE, "joint": loads.JOINT_BOLT_TORQUE, "clamp": loads.CLAMP_BOLT_TORQUE}[which]
    return f"tightened to {value:g} N m"


def stock(p: Params, rack: bool = True) -> list[tuple[str, float, str]]:
    """(section, length to buy in mm, what it is cut into)."""
    L, k = LY.layout(p), p.cradle
    t, w = k.plate_thickness, k.plate_width
    flat = 2 * (L.plate_height + SAW)
    cut = f"2 side plates of {L.plate_height:g} mm"
    if rack:
        flat += 2 * (L.rail_length + SAW) + 2 * (L.back_bar_length + SAW)
        cut += f", 2 rails of {L.rail_length:g} mm, 2 back bars of {L.back_bar_length:g} mm"
    return [
        (f"Flat bar {t:g} x {w:g} mm ({t / 25.4:.3g}\" x {w / 25.4:.3g}\"), hot-rolled mild steel (A36)", flat, cut),
        (f"Angle {k.foot_leg:g} x {k.foot_leg:g} x {k.foot_thickness:g} mm ({k.foot_leg / 25.4:.3g}\" x {k.foot_leg / 25.4:.3g}\" x {k.foot_thickness / 25.4:.3g}\"), mild steel (A36)",
         2 * (k.foot_length + SAW), f"2 feet of {k.foot_length:g} mm"),
    ]


# ----------------------------------------------------------------------
# electronics enclosure
def hardware_enclosure(p: Params) -> list[tuple[str, int, str]]:
    """(item, how many, what for): everything for the enclosure but the electronics themselves."""
    P, e, c, s = E.plan(p), p.enclosure, p.controller, p.supply
    block = next(h for h in E.holes(p) if h.what == "joint block").screw
    return [
        (f"M4 x {P.cover_screw:g} socket head cap screw with washer", 8, "cover to plate"),
        (f"M4 x {P.supply_screw:g} pan head screw with washer", 4,
         f"supply, from behind the plate; no longer, the supply allows {s.screw_depth_max:g} mm of screw"),
        (f"M4 threaded rod, {P.stud_length:g} mm long, with washer and nyloc nut", 2, "studs for the bar over the controller, screwed in flush with the back of the plate"),
        (f"Silicone thermal pad, 0.5 mm, {c.length:g} x {c.width:g} mm", 1, "under the controller"),
        ("M4 x 8 pan head screw with washer", 4, "brake resistor, on thermal compound"),
        ("M3 x 6 pan head screw", 2, "thermostat, on thermal compound, beside the brake resistor"),
        ("M5 x 16 pan head screw with washer", 1, "bridge (the clamp's input diode), on thermal compound"),
        ("M4 x 6 pan head screw", 5, "board tray (2) and, with washers, cable clamps (3)"),
        (block, 1, "joint block and its cap"),
        ("M3 x 10 pan head self-tapping screw with a 12 mm washer", 2, "hold the clamp board in its tray"),
        ("M4 x 10 pan head screw, two toothed washers, two ring terminals", 1, "earth: the cord's green wire and a link to the supply's earth terminal"),
        (f"Nylon P-clip for {e.motor_cable:g}, {e.signal_cable:g} and {e.mains_cable:g} mm cable", 3, "one of each: strain relief where the cables enter"),
        ("Two-core sheathed mains flex, 18 AWG (0.75 mm2)", 1, "about 0.6 m: the thermostat's wires, in the line conductor"),
        ("Two-way lever connector (WAGO 221-412)", 1, "joins that flex to the cord's line wire"),
        ("Insulated 6.3 mm receptacle, right-angle (flag)", 2, "on the thermostat's tabs"),
        ("Thermal compound", 1, "a small tube"),
    ]


def hardware_enclosure_rack(p: Params) -> list[tuple[str, int, str]]:
    k = p.cradle
    length = X.clamp_bolt_length(p)
    return [
        ("Back bar (rack_back_bar, as for the motor's clamp)", 2, "behind the upright, one at each ear of the plate"),
        ("Printed pad (rack_pad)", 2, "between each back bar and the upright; none under the plate, which is cooled by the steel"),
        (f"M{k.base_bolt:g} x {length:g} bolt with nut and two washers (or 3/8\"-16 x {math.ceil(length / 25.4 * 2) / 2:g}\")", 4,
         f"clamp bolts beside the upright, tightened to {E.CLAMP_TORQUE:g} N m and no more: the ears are aluminium"),
    ]


def hardware_enclosure_wall(p: Params) -> list[tuple[str, int, str]]:
    e = p.enclosure
    reach = e.plate_thickness + e.spacer
    return [
        (f"No. 10 x {math.ceil((reach + 32.0) / 25.4 * 4) / 4:g}\" pan head wood screw with washer (or 5 x {math.ceil((reach + 32.0) / 10.0) * 10:g} mm)", 4,
         "through the ears and the spacers into a stud or a solid board"),
        (f"Printed spacer (wall_spacer), {e.spacer:g} mm", 4, "hold the plate off the wall, so that air reaches its back"),
    ]


def sheet(p: Params) -> list[tuple[str, str]]:
    """(material, pieces) for the enclosure's aluminium."""
    e = p.enclosure
    pl, br = E.plate(p), E.bar(p)
    return [(f"Aluminium 6061 sheet, {e.plate_thickness:g} mm ({e.plate_thickness / 25.4:.3g}\")",
             f"plate {pl.size[0]:g} x {pl.size[1]:g} mm, bar {br.size[0]:g} x {br.size[1]:g} mm")]
