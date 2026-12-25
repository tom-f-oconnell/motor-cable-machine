"""Simple shapes for what goes in the enclosure and is bought: the supply, the controller, the
brake resistor, its thermostat, the bridge, the clamp board, the lever connectors, cable clamps,
cables and a few wires.  All in the enclosure's frame (see enclosure.py).

None of these is made.  Their sizes are from data sheets and listings; where a maker gives no
drawing (the controller's connectors, the thermostat's bracket) the shape is only a likeness.
The wires show roughly where each one runs and are left out of the overlap checks.
"""

from __future__ import annotations

from build123d import Pos, Rot
from cad_build.flat import Flat
from cad_build.geom import bent_rod, box, cyl_x, cyl_y, cyl_z, rod

from . import enclosure as E
from . import layout as LY
from . import rack as R
from . import standins as S
from .params import Params

TERMINAL_DECK = 17.0      # depth of the supply's terminal block, and its height
TERMINAL_TOP = 24.0
WIRE = 2.2                # radius drawn for a power wire
THIN = 1.3
CABLE_TAIL = 70.0         # of cable drawn below the plate


def supply(p: Params):
    P, s = E.plan(p), p.supply
    body = box(P.psu_x0, P.psu_x1, P.psu_y0 + TERMINAL_DECK, P.psu_y1, 0.0, s.height)
    body += box(P.psu_x0, P.psu_x1, P.psu_y0, P.psu_y0 + TERMINAL_DECK, 0.0, TERMINAL_TOP)
    body -= cyl_z(s.fan_diameter / 2, s.height - 3.0, s.height + 1.0, P.fan_x, P.fan_y)
    body += cyl_z(12.0, s.height - 3.0, s.height - 0.6, P.fan_x, P.fan_y)
    blades = [Pos(P.fan_x, P.fan_y, 0) * (Rot(0, 0, a) * box(10.0, s.fan_diameter / 2 - 1.5, -3.5, 3.5, s.height - 3.0, s.height - 1.6)) for a in range(0, 360, 60)]
    screws = [cyl_z(3.2, TERMINAL_TOP, TERMINAL_TOP + 1.4, E.terminal_x(p, n), P.psu_y0 + 8.5) for n in range(1, 10)]
    return body + blades + screws


def controller(p: Params):
    """The case, with a likeness of its fins (power-lead end) and its row of sockets (motor-lead end)."""
    P, c = E.plan(p), p.controller
    x0, x1 = P.lane_mid - c.width / 2, P.lane_mid + c.width / 2
    z0, z1 = E.PAD, E.PAD + c.height
    body = box(x0, x1, P.ctrl_y0, P.ctrl_y1, z0, z1)
    n = int((c.width - 12.0) // 6.0)
    first = P.lane_mid - (n - 1) * 3.0
    grooves = [box(first + i * 6.0 - 1.4, first + i * 6.0 + 1.4, P.ctrl_y1 - 0.48 * c.length, P.ctrl_y1 - 3.0, z1 - 3.0, z1 + 1.0) for i in range(n)]
    sockets = box(x0 + 7.0, x1 - 7.0, P.ctrl_y0 + 7.0, P.ctrl_y0 + 16.0, z1, z1 + 4.5)
    return body - grooves + sockets


def pad(p: Params):
    P, c = E.plan(p), p.controller
    return box(P.lane_mid - c.width / 2, P.lane_mid + c.width / 2, P.ctrl_y0, P.ctrl_y1, 0.0, E.PAD)


def studs(p: Params) -> list:
    """The two studs with their washers and nuts, on top of the bar."""
    P, e, c = E.plan(p), p.enclosure, p.controller
    top = E.PAD + c.height + e.plate_thickness
    out = []
    for sx in (-1, 1):
        x = P.lane_mid + sx * P.stud_dx
        out.append(rod((x, P.bar_y, 0.05), (x, P.bar_y, P.stud_length - e.plate_thickness), 1.9) + S.nut((x, P.bar_y, top), (x, P.bar_y, top + 1.0), 4.0))
    return out


def resistor(p: Params):
    P, r = E.plan(p), p.resistor
    hl, hw = r.length / 2, r.width / 2
    body = box(P.res_x - hl, P.res_x + hl, P.res_y - hw, P.res_y + hw, 0.0, E.RESISTOR_FLANGE)
    body += box(P.res_x - hl, P.res_x + hl, P.res_y - hw + 8.5, P.res_y + hw - 8.5, 0.0, r.height)
    tags = [box(min(P.res_x + sx * hl, P.res_x + sx * r.overall / 2), max(P.res_x + sx * hl, P.res_x + sx * r.overall / 2), P.res_y - 3.0, P.res_y + 3.0,
                r.height / 2 - 0.5, r.height / 2 + 0.5) for sx in (-1, 1)]
    heads = [cyl_z(3.6, E.RESISTOR_FLANGE, E.RESISTOR_FLANGE + 3.0, P.res_x + sx * r.hole_pitch_long / 2, P.res_y + sy * r.hole_pitch_across / 2) for sx in (-1, 1) for sy in (-1, 1)]
    return body + tags + heads


def thermostat(p: Params):
    P = E.plan(p)
    pitch, d, h = E.THERMOSTAT
    x, y = P.thermo_x, P.thermo_y
    body = box(x - pitch / 2 - 4.0, x + pitch / 2 + 4.0, y - d / 2, y + d / 2, 0.0, 0.8) + cyl_z(d / 2, 0.0, h, x, y)
    tabs = [box(x + sx * 4.0 - 0.4, x + sx * 4.0 + 0.4, y - 3.15, y + 3.15, h, h + 8.0) for sx in (-1, 1)]
    heads = [cyl_z(2.8, 0.8, 2.8, x + sx * pitch / 2, y) for sx in (-1, 1)]
    return body + tabs + heads


def bridge(p: Params):
    """The bridge rectifier that serves as the clamp's input diode, with its four tabs and its screw."""
    P = E.plan(p)
    a, h = E.BRIDGE
    x, y = P.bridge_x, P.bridge_y
    body = box(x - a / 2, x + a / 2, y - a / 2, y + a / 2, 0.0, h)
    tabs = [box(x + sx * 8.5 - 3.15, x + sx * 8.5 + 3.15, y + sy * 8.5 - 0.4, y + sy * 8.5 + 0.4, h, h + 8.0) for sx in (-1, 1) for sy in (-1, 1)]
    return body + tabs + cyl_z(4.6, h, h + 3.4, x, y)


def board(p: Params):
    """The clamp board with its tallest parts: two capacitors and the FET on its heat sink."""
    P, b = E.plan(p), p.board
    x, y, z = P.lane_mid, P.tray_mid, P.board_z
    top = z + b.thickness
    pcb = box(x - b.width / 2, x + b.width / 2, y - b.length / 2, y + b.length / 2, z, top)
    parts = [cyl_z(8.0, top, top + b.tallest, x + sx * 11.0, y + 16.0) for sx in (-1, 1)]
    parts.append(box(x - 17.0, x + 1.0, y - 28.0, y - 15.0, top, top + 27.0))
    parts.append(box(x + 6.0, x + 16.0, y - 26.0, y - 16.0, top, top + 5.0))
    parts.append(box(x + 6.0, x + 16.0, y - 10.0, y - 1.0, top, top + 5.0))
    return pcb + parts


def tray(p: Params):
    P = E.plan(p)
    return Pos(P.lane_mid, P.tray_mid, 0.0) * E.tray(p)


def tray_screws(p: Params) -> list:
    """The two screws with large washers that hold the board in its tray."""
    P, b = E.plan(p), p.board
    top = P.board_z + b.thickness
    out = []
    for sx in (-1, 1):
        x = P.lane_mid + sx * (b.width / 2 + E.TRAY_CLEAR + 3.5)
        out.append(cyl_z(6.0, top + 0.05, top + 1.0, x, P.tray_mid) + cyl_z(2.8, top + 1.0, top + 3.0, x, P.tray_mid))
    return out


def joint_block(p: Params):
    P = E.plan(p)
    return Pos(P.lane_mid, P.block_mid, 0.0) * E.joint_block()


def joint_cap(p: Params):
    P = E.plan(p)
    z = E.BLOCK_BASE + E.CONNECTOR[2]
    return Pos(P.lane_mid, P.block_mid, z) * E.joint_cap() + cyl_z(4.0, z + E.CAP + 0.05, z + E.CAP + 3.1, P.lane_mid, P.block_mid)


def connectors(p: Params) -> list:
    P = E.plan(p)
    cw, cd, ch = E.CONNECTOR
    out = []
    for px, py, _ in E.pockets():
        x, y = P.lane_mid + px, P.block_mid + py
        out.append(box(x - cw / 2, x + cw / 2, y - cd / 2, y + cd / 2, E.BLOCK_BASE + 0.02, E.BLOCK_BASE + ch - 0.02))
    return out


def cable_clamps(p: Params) -> list:
    """A P-clip round each cable, screwed to the plate beside it."""
    out = []
    for _, x, d, sx in E.cables(p):
        zc = d / 2 + 0.5
        loop = cyl_y(d / 2 + 2.0, E.CLIP_Y - 5.0, E.CLIP_Y + 5.0, x, zc) - cyl_y(d / 2 + 0.4, E.CLIP_Y - 6.0, E.CLIP_Y + 6.0, x, zc)
        loop -= box(x - d, x + d, E.CLIP_Y - 6.0, E.CLIP_Y + 6.0, -d, 0.0)
        tab = box(min(x, sx) - (4.5 if sx < x else 0.0), max(x, sx) + (4.5 if sx > x else 0.0), E.CLIP_Y - 5.0, E.CLIP_Y + 5.0, 0.0, E.CLIP_TAB)
        tab -= cyl_y(d / 2 + 0.4, E.CLIP_Y - 6.0, E.CLIP_Y + 6.0, x, zc)
        out.append(loop + tab + cyl_z(3.6, E.CLIP_TAB, E.CLIP_TAB + 3.0, sx, E.CLIP_Y))
    return out


def cable_stubs(p: Params) -> list:
    """Each cable from below the plate to just past its clamp, lying on the plate."""
    _, _, y0, _ = E.plate_box(p)
    return [rod((x, y0 - CABLE_TAIL, d / 2 + 0.5), (x, E.CLIP_Y + 9.0, d / 2 + 0.5), d / 2) for _, x, d, _ in E.cables(p)]


def earth(p: Params):
    P = E.plan(p)
    return cyl_z(4.5, 0.0, 2.4, P.earth_x, P.earth_y) + cyl_z(3.6, 2.4, 5.4, P.earth_x, P.earth_y)


def supply_screws(p: Params) -> list:
    t = p.enclosure.plate_thickness
    return [S.bolt((x, y, -t), (x, y, -0.05), 4.0) for x, y in E.supply_holes(p)]


def cover_screws(p: Params) -> dict[str, list]:
    e = p.enclosure
    top = e.height + e.front
    return {half: [S.bolt((x, y, top), (x, y, 0.2), 4.0) for x, y in pts] for half, pts in E.bosses(p).items()}


def wires(p: Params) -> list[tuple[str, object, str]]:
    """(name, shape, colour) of a few wires, roughly where they run."""
    P, e, r = E.plan(p), p.enclosure, p.resistor
    y_t = P.psu_y0 + 3.0                      # where a wire leaves the supply's terminal block
    z_t = 15.0
    ch = (P.lane_x1 + P.psu_x0) / 2           # middle of the channel
    port = P.block_y0 + 3.0                   # just inside a lower port of the joint block
    up = P.block_y1 - 3.0
    left, right = P.lane_mid + E.pockets()[0][0], P.lane_mid + E.pockets()[1][0]
    a, h = E.BRIDGE
    out = []
    # supply + to the bridge, bridge + up the channel to the bus connector
    xp = E.terminal_x(p, 8)
    out.append(("wire_plus_in", bent_rod([(xp, y_t, z_t), (xp, P.bridge_y + 9.0, z_t + 3.0), (P.bridge_x + 8.5, P.bridge_y + 9.0, h + 9.0)], WIRE), "wire_red"))
    out.append(("wire_bus", bent_rod([(P.bridge_x - 8.5, P.bridge_y + 9.0, h + 9.0), (ch - 3.0, P.psu_y0 + 4.0, 12.0), (ch - 3.0, P.block_y0 - 16.0, 12.0),
                                      (left - 5.0, P.block_y0 - 12.0, 8.0), (left - 5.0, port, 7.0)], WIRE), "wire_red"))
    # supply - up the channel to the ground connector
    xn = E.terminal_x(p, 5)
    out.append(("wire_minus", bent_rod([(xn, y_t, z_t), (xn, P.psu_y0 - 9.0, z_t), (ch + 3.0, P.psu_y0 - 9.0, 7.0), (ch + 3.0, P.block_y0 - 20.0, 7.0),
                                        (right + 5.0, P.block_y0 - 12.0, 8.0), (right + 5.0, port, 7.0)], WIRE), "wire_black"))
    # controller: power leads up into the joint block, motor leads down towards the motor cable
    c = p.controller
    z_lead = E.PAD + c.height / 2
    for name, x_from, x_to, colour in (("lead_plus", P.lane_mid - 9.0, left + 3.0, "wire_red"), ("lead_minus", P.lane_mid + 9.0, right - 3.0, "wire_black")):
        out.append((name, bent_rod([(x_from, P.ctrl_y1, z_lead), (x_from, P.ctrl_y1 + 9.0, z_lead), (x_to, P.block_y0 - 9.0, 8.0), (x_to, port, 7.0)], WIRE + 0.4), colour))
    for i in (-1, 0, 1):
        x_from = P.lane_mid + i * 14.0
        out.append((f"lead_phase_{i + 2}", bent_rod([(x_from, P.ctrl_y0, z_lead), (x_from, P.ctrl_y0 - 10.0, z_lead), (P.motor_x + i * 5.0, E.CLIP_Y + 20.0, 9.0),
                                                     (P.motor_x + i * 4.0, E.CLIP_Y + 9.0, e.motor_cable / 2 + 0.5)], WIRE + 0.4), "wire_blue"))
    # board to the joint block, and the two wires of the brake resistor
    z_b = P.board_z + p.board.thickness + 2.0
    out.append(("wire_board_bus", bent_rod([(left, P.tray_y0 + 8.0, z_b), (left, P.tray_y0 - 6.0, 9.0), (left, up, 7.0)], WIRE - 0.4), "wire_red"))
    out.append(("wire_board_ground", bent_rod([(right, P.tray_y0 + 8.0, z_b), (right, P.tray_y0 - 6.0, 9.0), (right, up, 7.0)], WIRE - 0.4), "wire_black"))
    z_tag = r.height / 2
    gate_y = P.comp_y0 + 9.0                  # the opening in the compartment's partition
    out.append(("wire_resistor_plus", bent_rod([(left + 7.0, up, 7.0), (left + 7.0, P.block_y1 + 9.0, 10.0), (P.lane_x1 + 3.0, P.block_y1 + 14.0, 10.0), (P.lane_x1 + 5.0, gate_y, 8.0),
                                                (P.comp_x0 + 3.0, gate_y + 2.0, 8.0), (P.res_x - r.overall / 2 + 1.0, P.res_y, z_tag)], WIRE - 0.4), "wire_red"))
    x_far = P.res_x + r.overall / 2 - 1.0
    out.append(("wire_resistor_minus", bent_rod([(P.lane_mid + 20.0, P.tray_mid, z_b), (P.lane_x1 + 9.0, P.tray_mid - 8.0, 12.0), (P.lane_x1 + 9.0, gate_y + 3.0, 11.0),
                                                 (P.comp_x0 + 5.0, gate_y + 5.0, 11.0), (P.res_x - r.length / 2 - 4.0, P.res_y - r.width / 2 - 3.5, r.height + 4.0),
                                                 (x_far + 3.0, P.res_y - r.width / 2 - 3.5, r.height + 4.0), (x_far + 3.0, P.res_y, z_tag + 4.0), (x_far, P.res_y, z_tag)], WIRE - 0.4), "wire_black"))
    # mains: three cores to the terminals, and the thermostat's two wires in one sheath
    z_m = e.mains_cable / 2 + 0.5
    for n, dx in ((1, 2.5), (2, 0.0), (3, -2.5)):
        xt = E.terminal_x(p, n)
        out.append((f"mains_core_{n}", bent_rod([(P.mains_x + dx, E.CLIP_Y + 8.0, z_m), (xt, P.psu_y0 - 9.0, z_t), (xt, y_t, z_t)], THIN), "mains"))
    x_l = E.terminal_x(p, 1)
    out.append(("thermostat_cable", bent_rod([(x_l + 3.0, P.psu_y0 - 6.0, z_t + 5.0), (x_l + 3.0, P.psu_y0 - 13.0, z_t + 9.0), (ch, P.psu_y0 - 13.0, 22.0), (ch, P.comp_y0 - 6.0, 22.0),
                                              (ch + 4.0, gate_y, 9.0), (P.comp_x0 + 6.0, gate_y - 2.0, 9.0), (P.thermo_x - 12.0, P.thermo_y - 6.0, 21.0), (P.thermo_x - 4.0, P.thermo_y, 21.0)],
                                             2.8), "mains"))
    return out


# ----------------------------------------------------------------------
# what the plate hangs on
def upright(p: Params, overhang: float = 85.0, wall: float = E.TUBE_WALL):
    """A piece of rack upright behind the plate, with a row of holes in each face."""
    k = p.rack
    t = p.enclosure.plate_thickness
    a, b = E.tube_strip(p)
    _, _, y0, y1 = E.plate_box(p)
    y0, y1 = y0 - overhang, y1 + overhang
    z1, z0 = -t, -t - k.tube_depth
    tube = box(a, b, y0, y1, z0, z1) - box(a + wall, b - wall, y0 - 1.0, y1 + 1.0, z0 + wall, z1 - wall)
    mid = (a + b) / 2
    holes = []
    for i in range(int((y1 - y0) // 50.8) + 1):
        y = y0 + 20.0 + i * 50.8
        if y < y1 - 12.0:
            holes.append(cyl_z(8.0, z0 - 1.0, z1 + 1.0, mid, y))
            if y + 25.4 < y1 - 12.0:
                holes.append(cyl_x(8.0, a - 1.0, b + 1.0, y + 25.4, (z0 + z1) / 2))
    return tube - holes


def back_bars(p: Params) -> list:
    """The two back bars behind the upright, as ``Flat``s: the same part as the motor clamp's."""
    P, k, c = E.plan(p), p.rack, p.cradle
    L = LY.layout(p)
    z = -p.enclosure.plate_thickness - k.tube_depth - k.pad_thickness - c.plate_thickness
    half = L.back_bar_length / 2
    out = []
    for y in E.ear_y(p):
        out.append(Flat("rack_back_bar", P.tube_x - half, P.tube_x + half, y - c.plate_width / 2, y + c.plate_width / 2, c.plate_thickness, z,
                          [(P.tube_x - P.clamp_dx, y, LY.BASE_HOLE), (P.tube_x + P.clamp_dx, y, LY.BASE_HOLE)]))
    return out


def clamp_bolt_length(p: Params) -> float:
    """Clamp bolts: through the plate, past the upright, through a pad and a back bar, with a washer each side and a nut."""
    k, c = p.rack, p.cradle
    stack = p.enclosure.plate_thickness + k.tube_depth + k.pad_thickness + c.plate_thickness
    return float(next((s for s in range(60, 201, 10) if s >= stack + 2 * 2.0 + 8.4 + 2.0), 200))


def back_pad(p: Params, y: float):
    """A printed pad between a back bar and the upright, its lips round the bar."""
    P, k = E.plan(p), p.rack
    z = -p.enclosure.plate_thickness - k.tube_depth
    return Pos(P.tube_x, y, z) * (Rot(0, 0, 90) * (Rot(180, 0, 0) * R.pad(p)))


def wall_board(p: Params, thickness: float = 18.0):
    e = p.enclosure
    x0, x1, y0, y1 = E.plate_box(p)
    z1 = -e.plate_thickness - e.spacer
    return box(x0 - 70.0, x1 + 70.0, y0 - 70.0, y1 + 70.0, z1 - thickness, z1)


def wall_points(p: Params) -> list[tuple[float, float]]:
    P = E.plan(p)
    return [(x, y) for y in E.ear_y(p) for x in (P.wall_x0, P.wall_x1)]
