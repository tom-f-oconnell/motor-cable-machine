"""Simple shapes for the bought parts, so that the pictures and the clearance checks have something to
check against: the motor, the threaded adapter, washers, nuts, screws, the cord, a floor and an upright.

None of these is made.  The motor is the least certain: its sizes are the ``[motor]`` parameters,
which are guesses until measured.
"""

from __future__ import annotations

import math

from build123d import Pos
from cad_build.geom import box, cyl_y, cyl_z, hex_y, hex_z, reframe, revolve_rz, rod

from . import drum as D
from . import layout as LY
from .params import Params


def along_y(part):
    """A part modelled about +z, turned so that its axis is +y (its x becomes z, its y becomes x)."""
    return reframe(part, (0, 0, 1), (0, 1, 0))


def on_axle(part_z, y0: float, axle_height: float):
    """Place a part modelled about +z (from z = 0) on the axle, starting at ``y0``."""
    return Pos(0, y0, axle_height) * along_y(part_z)


def motor_shell(p: Params, L: LY.Layout):
    """Shell, side covers, the freewheel thread on the drum side and the disc mount on the other."""
    m = p.motor
    r, half = m.shell_diameter / 2, m.shell_width / 2
    face = min(half, L.y_seat - 0.5)                    # the cover next to the freewheel thread
    thread = LY.FREEWHEEL_THREAD_DIAMETER / 2 - 0.05
    hub = m.axle_diameter / 2 + 3.0
    disc = (p.motor.disc_bolt_circle + 14.0) / 2          # the boss a brake disc bolts to
    profile = [
        (hub, L.y_disc), (disc, L.y_disc), (disc, -half), (r - 12.0, -half), (r, -half + 6.0),
        (r, face - 6.0), (r - 12.0, face), (thread, face), (thread, L.y_seat + m.thread_length), (hub, L.y_seat + m.thread_length),
    ]
    return Pos(0, 0, L.axle_height) * along_y(revolve_rz(profile))


def axle(p: Params, L: LY.Layout):
    """The axle with its two flats (outside the locknuts) and its locknuts."""
    m = p.motor
    bar = cyl_y(m.axle_diameter / 2, L.y_end_other, L.y_end_drum, 0.0, L.axle_height)
    f = m.axle_flats / 2
    big = m.axle_diameter
    cuts = []
    for y0, y1 in ((L.y_lock, L.y_end_drum + 1.0), (L.y_end_other - 1.0, -L.y_lock)):
        cuts += [box(f, big, y0, y1, L.axle_height - big, L.axle_height + big), box(-big, -f, y0, y1, L.axle_height - big, L.axle_height + big)]
    bar = bar - cuts
    nut_r = m.locknut_diameter * math.sqrt(3) / 4      # across flats, for a hexagon that wide across corners
    nuts = [hex_y(2 * nut_r, L.y_lock - 9.0, L.y_lock, 0.0, L.axle_height), hex_y(2 * nut_r, -L.y_lock, -L.y_lock + 9.0, 0.0, L.axle_height)]
    sleeves = [cyl_y(m.axle_diameter / 2 + 3.0, L.y_seat + m.thread_length - 0.5, L.y_lock - 9.0, 0.0, L.axle_height),
               cyl_y(m.axle_diameter / 2 + 3.0, -L.y_lock + 9.0, L.y_disc + 0.5, 0.0, L.axle_height)]
    return bar + nuts + sleeves


def adapter(p: Params):
    """Threaded disc adapter, about +z from z = 0: a plate with six M5 holes (drawn round, it is lobed)."""
    a = p.adapter
    plate = cyl_z(a.outer_diameter / 2, 0.0, a.thickness) - cyl_z(LY.FREEWHEEL_THREAD_DIAMETER / 2, -1.0, a.thickness + 1.0)
    holes = [cyl_z(2.5, -1.0, a.thickness + 1.0, a.bolt_circle / 2 * math.cos(math.radians(60 * i)), a.bolt_circle / 2 * math.sin(math.radians(60 * i))) for i in range(6)]
    return plate - holes


def washer_z(d_in: float, d_out: float, t: float):
    return cyl_z(d_out / 2, 0.0, t) - cyl_z(d_in / 2, -1.0, t + 1.0)


def axle_hardware(p: Params, L: LY.Layout) -> dict:
    """Spacer washers, the washers under the nuts, and the nuts, on both sides."""
    m, k = p.motor, p.cradle
    w = washer_z(m.axle_diameter + 1.0, k.axle_washer_diameter, k.axle_washer)
    nut = hex_z(22.0, 0.0, k.axle_nut) - cyl_z(m.axle_diameter / 2, -1.0, k.axle_nut + 1.0)
    h, t = L.axle_height, k.plate_thickness
    out = {"spacers": [on_axle(w, L.y_lock + i * k.axle_washer, h) for i in range(L.spacer_washers)]}
    out["washers"] = [on_axle(w, L.y_plate_drum + t, h), on_axle(w, L.y_plate_other - t - k.axle_washer, h)]
    out["nuts"] = [on_axle(nut, L.y_plate_drum + t + k.axle_washer, h), on_axle(nut, L.y_plate_other - t - k.axle_washer - k.axle_nut, h)]
    return out


def drum_screws(p: Params, L: LY.Layout) -> list:
    """Six M5 socket head screws and the M6 button head on the cord's eye, placed in the drum's frame."""
    out = []
    seat = L.drum_length - L.cbore_depth
    for i in range(6):
        x, y = p.adapter.bolt_circle / 2 * math.cos(math.radians(60 * i)), p.adapter.bolt_circle / 2 * math.sin(math.radians(60 * i))
        out.append(cyl_z(4.25, seat, seat + LY.M5_HEAD_HEIGHT, x, y) + cyl_z(2.45, seat - L.bolt_length, seat, x, y))
    ax, ay, floor = D.anchor_point(p)
    head0 = floor + p.cord.diameter
    out.append(cyl_z(LY.ANCHOR_HEAD_DIAMETER / 2, head0, head0 + LY.ANCHOR_HEAD_HEIGHT, ax, ay) + cyl_z(2.45, floor - 10.0, head0, ax, ay))
    return out


def bolt(a, b, d: float):
    """A screw from under its head at ``a`` to its end at ``b``, with a washer under a round head."""
    n = math.dist(a, b)
    u = tuple((q - w) / n for w, q in zip(a, b))
    back = lambda t: tuple(w - t * e for w, e in zip(a, u))   # noqa: E731
    return rod(a, b, d / 2 - 0.05) + rod(back(0.2 * d), a, d) + rod(back(0.85 * d), back(0.2 * d), 0.8 * d)


def nut(at, towards, d: float):
    """A nut on a washer: the washer's face at ``at``, the nut on the side of ``towards``."""
    n = math.dist(at, towards)
    u = tuple((q - w) / n for w, q in zip(at, towards))
    out = lambda t: tuple(w + t * e for w, e in zip(at, u))   # noqa: E731
    return rod(at, out(0.2 * d), d) + rod(out(0.2 * d), out(1.05 * d), 0.85 * d) - rod(out(-1.0), out(1.05 * d + 1.0), d / 2)


def cord_run(p: Params, L: LY.Layout, start, length: float):
    """The cord from where it leaves the drum, straight along +x."""
    x, y, z = start
    return rod((x, y, z), (x + length, y, z), p.cord.diameter / 2)


def board(p: Params, L: LY.Layout):
    """A piece of floor under the feet."""
    k = p.cradle
    return box(-k.foot_length / 2 - 40.0, k.foot_length / 2 + 40.0, L.y_base_other - 45.0, L.y_base_drum + 45.0, -p.floor.thickness, 0.0)


def upright(p: Params, L: LY.Layout, length: float = 520.0, wall: float = 3.0):
    """A piece of rack upright along x, with a row of holes in each face, behind the rails."""
    r = p.rack
    y0, y1, z1 = r.offset - r.tube_width / 2, r.offset + r.tube_width / 2, L.z_tube
    z0 = z1 - r.tube_depth
    tube = box(-length / 2, length / 2, y0, y1, z0, z1) - box(-length / 2 - 1.0, length / 2 + 1.0, y0 + wall, y1 - wall, z0 + wall, z1 - wall)
    holes = []
    n = int(length / 2 // 50.8)
    for i in range(-n, n + 1):
        holes.append(cyl_z(8.0, z0 - 1.0, z1 + 1.0, i * 50.8, r.offset))
        holes.append(cyl_y(8.0, y0 - 1.0, y1 + 1.0, i * 50.8 + 25.4, (z0 + z1) / 2))
    return tube - holes
