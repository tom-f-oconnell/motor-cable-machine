"""What to buy: screws and washers, and the lengths of steel, as they follow from the parameters."""

from __future__ import annotations

import math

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
