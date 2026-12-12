"""Where every part sits, and the copper shapes of the power stage.

Coordinates are millimetres, origin at the board's top-left corner, X right,
Y down (KiCad's frame).  Rotations are KiCad footprint orientations (degrees,
counter-clockwise on screen).

The power stage, connectors and ICs are placed by hand below.  The ~190 small
parts around them are placed by ``auto_place``: each one goes to the nearest
free spot beside the pin it serves.
"""

import math

from . import fpgeom
from .circuit import PHASES

BOARD_W, BOARD_H = 100.0, 110.0
HOLE_KEEPOUT = 3.3            # radius kept clear around M3 holes (screw head)

# ---- bridge geometry ---------------------------------------------------------
CELL_X = (17.0, 40.0, 63.0)   # left edge of each half-bridge cell (phase A, B, C)
COL_W = 10.0                  # width of the high-side and of the low-side column
COL_GAP = 0.6                 # between the VBUS strip and the GND strip inside a cell
CELL_W = 2 * COL_W + COL_GAP  # 20.6
CHAN_W = CELL_X[1] - CELL_X[0] - CELL_W   # 2.4 mm routing channel between cells
Y_TOP = 2.5                   # top of the VBUS / GND strips
Y_HS = 35.5                   # origin of the high-side FET (drain tab up)
Y_LS = Y_HS + 2.5             # origin of the low-side FET (rotated 180, drain tab down)
Y_SHUNT = 28.7
Y_STRIP_GND_BOT = 27.1        # bottom of the GND strip (just under the shunt's ground pad)
Y_LSI_TOP, Y_LSI_BOT = 30.4, 35.8   # low-side source island
Y_PH_TOP, Y_PH_BOT = 37.4, 55.5     # phase island
Y_PHPAD = 51.5
Y_BULK = 10.0
TAP_OFF = 0.4                 # sense-tap origin sits this far inside the gap between the shunt pads
X_LEFT = 14.6                 # the input stage owns everything left of this (down to Y_LEFT_BOT)
Y_LEFT_BOT = 57.0


# Which cell each phase uses.  The gate driver sits below the bridge and numbers its phase pins
# counter-clockwise, so phase A has to be the right-hand cell for the gate and sense traces to fan
# out without crossing one another.  (Motor phase order is arbitrary; the firmware detects it.)
PHASE_CELL = (2, 1, 0)


def pcell(k):
    """Cell of phase number k (0 = A)."""
    return cell(PHASE_CELL[k])


def cell(k):
    """Key coordinates of half-bridge cell k, counted from the left."""
    x0 = CELL_X[k]
    return {
        "x0": x0, "hs_x": x0 + 3.18, "ls_x": x0 + 17.42, "xb": x0 + COL_W + COL_GAP / 2,
        "shunt_x": x0 + 15.02, "ls0": x0 + COL_W + COL_GAP, "x1": x0 + CELL_W,
        "chan_l": x0 - CHAN_W / 2, "chan_r": x0 + CELL_W + CHAN_W / 2,
    }


def fixed_positions():
    """Hand-placed parts: {ref: (x, y, rotation)}."""
    P = {}
    # mounting holes, fiducials
    P["H1"], P["H2"], P["H3"], P["H4"] = (4, 4, 0), (96, 4, 0), (4, 106, 0), (96, 106, 0)
    P["FID1"], P["FID2"], P["FID3"] = (2.0, 8.5, 0), (91.3, 108.3, 0), (2.0, 100.8, 0)
    # ------------------------------------------------------------ bridge
    for k, x in enumerate(PHASES):
        c = pcell(k)
        P["Q%d" % (2 * k + 1)] = (c["hs_x"], Y_HS, 0)
        P["Q%d" % (2 * k + 2)] = (c["ls_x"], Y_LS, 180)
        P["RS%d" % (k + 1)] = (c["shunt_x"], Y_SHUNT, 90)
        P["J%d" % (11 + k)] = (c["xb"], Y_PHPAD, 0)
        P["CB%d" % (k + 1)] = (c["xb"], Y_BULK, 0)
        # commutation capacitors: 100n and two 4.7u across the VBUS|GND gap inside the cell
        P["CD%d5" % (k + 1)] = (c["xb"], 19.95, 0)
        P["CD%d1" % (k + 1)] = (c["xb"], 22.4, 0)
        P["CD%d2" % (k + 1)] = (c["xb"], 25.7, 0)
        # two 1u across the channel on the cell's left (GND strip of the neighbour | this VBUS strip)
        P["CD%d3" % (k + 1)] = (c["chan_l"], 21.6, 180)     # pad 1 (VBUS) on the right
        P["CD%d4" % (k + 1)] = (c["chan_l"], 24.0, 180)
        # Kelvin taps: pad 1 straddles the inner edge of a shunt pad (2.07 mm from the shunt's centre),
        # pad 2 continues from it into the gap between the shunt's pads
        P["NT%d" % (2 * k + 1)] = (c["shunt_x"] + 0.8, Y_SHUNT + 2.07 - TAP_OFF, 90)     # on the LS-source pad
        P["NT%d" % (2 * k + 2)] = (c["shunt_x"] + 0.8, Y_SHUNT - 2.07 + TAP_OFF, 270)    # on the ground pad
    P["RT1"] = (cell(2)["chan_l"], 53.0, 90)
    # ------------------------------------------------------- input, left region
    # Top to bottom: GND wire pad, ideal-diode controller, ideal-diode FET, TVS, VIN+ wire pad.
    # The supply current runs VIN+ pad -> up the left edge into the FET's source -> out of its drain
    # tab to the right, straight into the VBUS strip of the left-hand cell.
    P["J2"] = (10.3, 8.5, 0)                # GND
    P["D101"] = (2.3, 16.7, 90)             # controller ground to VIN: anode up, cathode (pad 1) down
    P["D102"] = (7.6, 14.5, 180)            # controller ground to GND: cathode (pad 1) right, on the GND copper
    P["C102"] = (5.6, 19.6, 180)            # across the controller's supply, right above its pins
    P["U10"] = (4.45, 22.9, 180)            # IN / GATE / OUT pins face down towards the FET; GATE is above the gate pad
    P["R101"] = (7.7, 22.0, 90)             # feeds the controller from VBUS (pad 1, bottom)
    P["R102"] = (11.6, 24.2, 90)            # bleed resistor: VBUS (pad 1, bottom) to the GND tab above it
    P["R103"] = (9.4, 24.2, 90)             # top of the bus-voltage divider: VBUS (pad 1, bottom)
    P["Q8"] = (8.1, 29.5, 270)              # ideal-diode FET: gate and source left (VIN), drain tab right (VBUS)
    P["D103"] = (11.6, 42.2, 270)           # TVS, cathode (pad 1) up on the tab under the FET's drain
    P["J1"] = (5.7, 51.8, 0)                # VIN+
    P["C101"] = (11.2, 51.5, 90)            # VIN (pad 1, bottom) to the TVS's ground island
    # ------------------------------------------------------ brake, right region
    P["J3"] = (92.6, 15.0, 0)               # BRK+
    P["J4"] = (92.6, 25.0, 0)               # BRK-
    P["D104"] = (98.2, 20.0, 270)           # cathode up on VBUS
    P["Q7"] = (90.7, 38.0, 0)
    P["U12"] = (88.6, 47.2, 90)
    P["U11"] = (95.0, 52.0, 0)
    P["U13"] = (88.8, 56.0, 0)
    P["J5"] = (88.0, 5.0, 180)              # thermostat connector, opening to the top edge
    # --------------------------------------------------------------- logic
    P["U2"] = (48.5, 68.0, 270)             # gate driver: phase-A pins up, B/C pins left, logic right/down
    P["U1"] = (64.0, 84.0, 270)             # MCU: analog pins left (towards the driver)
    P["Y1"] = (53.4, 80.6, 90)
    P["U3"] = (88.9, 73.5, 270)             # radio module, antenna over the right edge
    P["J40"] = (95.92, 88.0, 90)            # USB-C for the radio, right edge
    P["J20"] = (83.3, 105.92, 0)            # USB-C for the motor controller, bottom edge
    P["U14"] = (78.4, 98.8, 90)
    P["U15"] = (90.2, 96.5, 0)
    # bottom-edge connectors (openings face down)
    P["J30"] = (17.5, 104.9, 180)           # SENSOR
    P["J31"] = (34.5, 104.9, 180)           # ENCODER SPI
    P["J32"] = (51.5, 104.9, 180)           # LOAD CELL
    P["J23"] = (66.6, 104.75, 180)          # I2C
    # left-edge connectors (openings face left).  The library footprints of the 2-pin and of the
    # 4/6-pin headers are drawn facing opposite ways, hence the different rotations.
    P["J33"] = (5.0, 62.0, 270)             # FAN
    P["J6"] = (5.0, 75.0, 270)              # E-STOP
    P["J22"] = (5.25, 90.0, 90)             # CAN
    # supplies
    # two identical buck converter cells: 12 V at y = 62, 5 V at y = 77.  Input capacitors hard
    # against VIN/GND on the left, switch node straight across to the inductor on the right.
    for u, ind, n, y in (("U4", "L101", 150, 62.0), ("U5", "L102", 160, 77.0)):
        P[u] = (18.1, y, 270)                       # pins 1-4 (GND, EN, VIN, RT) left; SW, BOOT, FB right
        P[ind] = (27.5, y, 0)
        P["C%d" % n] = (13.3, y - 0.63, 90)         # 100n: GND pad level with pin 1, VIN pad with pin 3
        P["C%d" % (n + 1)] = (11.4, y - 0.63, 90)   # 1u beside it
        P["C%d" % (n + 2)] = (11.4, y + 4.3, 270)   # second 1u, its VIN pad next to the first one's
        P["C%d" % (n + 3)] = (20.3, y - 3.7, 0)     # bootstrap, SW pad above the SW pin
        P["R%d" % n] = (13.3, y + 3.0, 270)         # frequency-set resistor at the RT pin
        P["R%d" % (n + 2)] = (19.7, y + 4.0, 180)   # feedback divider below the FB pin
        P["R%d" % (n + 1)] = (22.2, y + 5.6, 180)
    P["U6"] = (72.0, 71.0, 0)               # 3.3 V for the MCU
    P["U7"] = (79.5, 68.0, 0)               # 3.3 V for the radio
    P["U9"] = (15.5, 92.5, 0)               # CAN transceiver
    P["U8"] = (46.0, 94.5, 0)               # load-cell ADC
    P["Q20"] = (14.6, 70.6, 0)              # fan switch
    P["D501"] = (6.0, 67.6, 0)              # fan flyback diode under the fan connector, anode (pad 2) right
    # gate driver, top side: ten pins on 4.5 mm want eight parts.  Two rows of upright 0603s with
    # lanes between them; charge-pump and bootstrap-supply capacitors nearest, bulk further out.
    ux, uy = P["U2"][0], P["U2"][1]
    P["C301"] = (ux + 3.0, uy - 6.05, 90)   # charge-pump flying capacitor: CPH (pad 1) down
    P["C302"] = (ux + 0.4, uy - 6.05, 90)   # VCP (pad 1, down) to VDRAIN
    P["R302"] = (ux - 1.8, uy - 6.05, 90)   # low-side gate A
    P["C309"] = (ux - 3.3, uy - 6.05, 270)  # sense filter A: SNA down, SPA (pad 1) up
    P["R301"] = (ux - 0.7, uy - 9.1, 90)    # high-side gate A, behind the lane between C302 and R302
    P["C303"] = (ux + 0.9, uy - 9.1, 90)    # VDRAIN decoupling: VBUS (pad 1) down, next to C302's VBUS pad
    P["C306"] = (ux + 2.4, uy - 9.1, 90)    # VM decoupling
    # MCU supply and oscillator parts, each at its pins (inside the keep-clear ring the other small
    # parts respect), 1.5 mm off the pin row so that two tracks can still pass between
    P["C401"] = (60.5, 75.55, 0)            # VDD 64 / VSS 63 (top-left corner)
    P["C402"] = (61.0, 92.45, 180)          # VDD 19 / VSS 18
    P["C409"] = (66.3, 92.45, 180)          # VCAP_1 (pin 31)
    P["C403"] = (69.3, 92.45, 0)            # VDD 32
    P["C404"] = (72.5, 78.3, 90)            # VDD 48
    P["C410"] = (72.5, 81.3, 270)           # VCAP_2 (pin 47)
    P["C407"] = (55.5, 86.5, 90)            # VDDA 13 / VSSA 12
    P["FB101"] = (55.5, 89.6, 90)           # ferrite into VDDA, analog side up
    P["C412"] = (52.9, 76.8, 0)             # crystal load capacitors, one at each end of the crystal
    P["C411"] = (53.2, 84.4, 180)
    # boot straps, SWD header
    P["Q21"] = (80.3, 62.5, 0)              # holds the radio in reset while BOOT is bridged
    P["JP1"] = (76.5, 79.0, 0)              # BOOT jumper pads
    P["JP2"] = (86.0, 90.5, 0)              # ESP BOOT jumper pads
    P["J21"] = (58.0, 59.3, 90)             # SWD header, pins along X
    return P


# ---------------------------------------------------------------------- zones
def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def zones():
    """Copper areas: list of dicts(layers, net, pts, prio, name).  Higher prio wins where they overlap."""
    Z = []

    def add(layers, net, pts, prio, name, **kw):
        Z.append(dict(layers=layers, net=net, pts=pts, prio=prio, name=name, **kw))

    for k, x in enumerate(PHASES):
        c = pcell(k)
        x0 = c["x0"]
        # top layer: VBUS strip over the high-side drain, GND strip down to the shunt
        add(["F.Cu"], "VBUS", rect(x0, Y_TOP, x0 + COL_W, Y_HS + 0.6), 20, "vbus_strip_" + x)
        add(["F.Cu"], "GND", rect(c["ls0"], Y_TOP, c["x1"], Y_STRIP_GND_BOT), 20, "gnd_strip_" + x)
        add(["F.Cu"], "LS_" + x, rect(c["ls0"] + 0.2, Y_LSI_TOP, x0 + 19.1, Y_LSI_BOT), 20, "ls_island_" + x)
        # phase island: both columns below the FETs, down past the wire pad; notch for the high-side gate pad
        ph = [(x0 + 1.5, Y_PH_TOP + 0.4), (c["x1"], Y_PH_TOP + 0.4), (c["x1"], Y_PH_BOT), (x0 + 0.2, Y_PH_BOT),
              (x0 + 0.2, Y_HS + 5.4), (x0 + 1.5, Y_HS + 5.4)]
        add(["F.Cu"], "PH_" + x, ph, 20, "phase_" + x)
        # inner layers under the phase island carry the same net (current sharing and heat spreading)
        add(["In2.Cu", "B.Cu"], "PH_" + x, rect(x0 + 0.2, Y_PH_TOP + 0.4, c["x1"], Y_PH_BOT), 20, "phase_in_" + x)
        # pads of the channel capacitors reach across the 2.4 mm channel: small tabs on each side
        for yy in (21.6, 24.0):
            add(["F.Cu"], "VBUS", rect(x0 - 0.5, yy - 0.95, x0 + 0.1, yy + 0.95), 21, "tab_v_%s" % x)
            add(["F.Cu"], "GND", rect(x0 - CHAN_W - 0.1, yy - 0.95, x0 - CHAN_W + 0.5, yy + 0.95), 21, "tab_g_%s" % x)
    # VBUS on the two lower layers under the whole capacitor band, and across to the brake pad
    add(["In2.Cu", "B.Cu"], "VBUS", rect(CELL_X[0] - 0.9, Y_TOP, 99.0, Y_STRIP_GND_BOT - 0.6), 20, "vbus_plane")
    for k in range(3):
        x0 = CELL_X[k]
        add(["In2.Cu", "B.Cu"], "VBUS", rect(x0, Y_STRIP_GND_BOT - 0.7, x0 + COL_W, Y_HS + 0.6), 20, "vbus_under_hs")
    # ---- input stage (left of the bridge)
    # ground: around the GND wire pad, a tab for the controller's ground diode, and a strip down the
    # channel for the capacitors that bridge to the first cell's VBUS strip and for the bleed resistor
    add(["F.Cu"], "GND", [(7.4, 4.6), (14.4, 4.6), (14.4, 15.8), (8.0, 15.8), (8.0, 12.7), (6.4, 12.7), (6.4, 7.6),
                          (7.4, 7.6)], 20, "gnd_in")
    add(["F.Cu"], "GND", rect(12.3, 15.6, CELL_X[0] - CHAN_W + 0.5, 25.4), 20, "gnd_left")
    add(["F.Cu"], "GND", rect(11.0, 22.9, 12.5, 23.9), 20, "gnd_bleed_tab")
    # ideal diode: the drain joins the VBUS strip of the first cell; tabs for the two resistors and the TVS
    add(["F.Cu"], "VBUS", rect(7.4, 26.2, CELL_X[0] + 0.1, 36.4), 20, "q8_drain")
    add(["F.Cu"], "VBUS", rect(8.7, 24.5, 12.3, 26.3), 20, "vbus_res_tab")
    add(["F.Cu"], "VBUS", rect(9.8, 36.3, 13.4, 40.0), 20, "tvs_tab")
    # VIN: from the wire pad up the left edge to the source fingers, on three layers
    vin = [(2.2, 28.0), (6.8, 28.0), (6.8, 37.0), (9.2, 37.0), (9.2, 56.2), (2.2, 56.2)]
    add(["F.Cu"], "VIN", vin, 20, "vin_island")
    add(["In2.Cu", "B.Cu"], "VIN", vin, 20, "vin_under")
    add(["F.Cu"], "VIN", rect(9.1, 52.2, 12.3, 54.0), 20, "vin_cap_tab")
    add(["F.Cu"], "GND", rect(9.7, 44.4, 13.5, 50.8), 20, "gnd_tvs")
    # brake: BRK+ on VBUS, the switch node from BRK- down to the FET drain, ground under the source
    add(["F.Cu"], "VBUS", rect(88.4, 11.0, 99.4, 19.3), 20, "brk_plus")
    add(["F.Cu"], "BRK_SW", rect(87.4, 21.1, 99.4, 38.7), 20, "brk_sw")
    add(["F.Cu"], "GND", rect(88.9, 40.3, 99.0, 44.7), 20, "brk_gnd")
    # everything else: ground. In1 is an unbroken plane; the other layers fill what is left.
    board = rect(0, 0, BOARD_W, BOARD_H)
    add(["In1.Cu"], "GND", board, 1, "gnd_plane")
    add(["F.Cu", "B.Cu", "In2.Cu"], "GND", board, 0, "gnd_fill")
    return Z


def stitching():
    """Vias that tie the power copper of the different layers together: (x, y, net, diameter, drill).

    Power vias are 0.8/0.4 mm (about 2 A each for a 10 K rise).  None sits in a solder pad.
    """
    V = []

    def grid(net, xs, ys, d=0.8, drill=0.4):
        for y in ys:
            for x in xs:
                V.append((round(x, 3), round(y, 3), net, d, drill))

    for k, x in enumerate(PHASES):
        x0 = pcell(k)["x0"]
        # VBUS strip (top) to the VBUS planes on the two lower layers
        grid("VBUS", [x0 + 2.2, x0 + 4.7, x0 + 7.2], [13.5, 16.5, 19.5, 22.5, 26.6])
        # GND strip to the ground plane
        grid("GND", [x0 + 14.2, x0 + 18.2], [13.5, 16.5, 19.5, 23.2])
        # phase island to its copies on the two lower layers: under the high-side source, under the
        # low-side drain tab, and around the wire pad
        grid("PH_" + x, [x0 + 2.4, x0 + 4.0, x0 + 5.6, x0 + 7.2, x0 + 8.8], [41.2])
        grid("PH_" + x, [x0 + 11.4, x0 + 13.5, x0 + 15.6, x0 + 17.7, x0 + 19.8], [46.9])
        grid("PH_" + x, [x0 + 2.5, x0 + 5.0], [44.5, 48.0, 51.5])
        grid("PH_" + x, [x0 + 15.6, x0 + 18.4], [49.5, 52.5])
    # VIN: both sides of the ideal-diode FET's source pad, and between the FET and the wire pad
    grid("VIN", [2.75, 6.15], [29.5, 31.5, 33.5, 35.5])
    grid("VIN", [3.2, 5.7, 8.2], [39.5, 42.5, 45.5])
    # ground returns: TVS island, brake FET source
    grid("GND", [10.5, 11.6, 12.7], [48.2])
    grid("GND", [90.0, 91.8, 93.6, 95.4, 97.2], [43.8])
    grid("GND", [98.1], [41.6])
    # heat path of the gate driver: its exposed pad down to the ground plane
    ux, uy = fixed_positions()["U2"][:2]
    grid("GND", [ux - 0.55, ux + 0.55], [uy - 0.55, uy + 0.55], d=0.6, drill=0.3)
    return V


def keepouts():
    """Areas where no small part may be auto-placed: (x0, y0, x1, y1, why)."""
    K = []
    for k in range(3):
        c = cell(k)
        K.append((c["x0"] - 0.3, 0, c["x1"] + 0.3, Y_PH_BOT + 0.5, "bridge cell"))
        K.append((c["chan_l"] - CHAN_W / 2, 19.0, c["chan_l"] + CHAN_W / 2, Y_PH_BOT + 0.5, "channel"))
    K.append((cell(2)["x1"], 19.0, cell(2)["x1"] + CHAN_W, Y_PH_BOT + 0.5, "channel"))
    K.append((0, 0, X_LEFT, Y_LEFT_BOT, "input stage"))
    K.append((86.0, 10.5, 100, 45.0, "brake power"))
    K.append((94.3, 65.5, 100.5, 81.5, "antenna"))
    return K


# ------------------------------------------------------------------ geometry
def to_board(pos, fx, fy):
    x, y, rot = pos[:3]
    dx, dy = fpgeom.rotate(fx, fy, rot)
    return x + dx, y + dy


def part_box(part, pos, margin=0.0):
    """Axis-aligned box of the part (pads and body) on the board."""
    g = fpgeom.footprint(part.type.footprint)
    b = g.box
    pb = g.pad_box
    x0, y0, x1, y1 = min(b[0], pb[0]), min(b[1], pb[1]), max(b[2], pb[2]), max(b[3], pb[3])
    pts = [to_board(pos, cx, cy) for cx, cy in ((x0, y0), (x0, y1), (x1, y0), (x1, y1))]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin)


def pad_xy(part, pos, pin):
    """Centre of the part's pad(s) for ``pin`` on the board (mean if several pads share the number)."""
    g = fpgeom.footprint(part.type.footprint)
    pads = g.pad(pin)
    if not pads:
        raise KeyError("%s has no pad %s" % (part.ref, pin))
    pts = [to_board(pos, p[1], p[2]) for p in pads]
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


# -------------------------------------------------------------- auto-placement
RAILS = {"GND", "+3V3", "+3V3A", "+3V3E", "+5V", "+12V", "VBUS", "VBUS_F"}
SMALL_MARGIN = 0.3      # gap kept around each auto-placed part
RING = {"U1": 2.2, "U2": 2.2, "U3": 1.2, "U8": 0.6, "J20": 0.8, "J40": 0.8}   # room for escape routing


def outward(circuit, placed, ref, pin):
    """Unit vector pointing away from the body of part ``ref`` at its pad ``pin`` (board frame), or
    None when the pad is not on the part's rim (exposed pads) or the part is too small for it to matter."""
    part = circuit.parts[ref]
    if len(part.type.pins) < 8:
        return None
    g = fpgeom.footprint(part.type.footprint)
    pb = g.pad_box
    cx, cy = (pb[0] + pb[2]) / 2, (pb[1] + pb[3]) / 2
    hw, hh = (pb[2] - pb[0]) / 2, (pb[3] - pb[1]) / 2
    pads = g.pad(pin)
    if not pads or hw <= 0 or hh <= 0:
        return None
    dx, dy = (pads[0][1] - cx) / hw, (pads[0][2] - cy) / hh
    if max(abs(dx), abs(dy)) < 0.6:
        return None
    n = (math.copysign(1.0, dx), 0.0) if abs(dx) >= abs(dy) else (0.0, math.copysign(1.0, dy))
    return fpgeom.rotate(n[0], n[1], placed[ref][2])


def _anchor(circuit, part, placed, order_index, majors):
    """Pick the pad this part should sit next to.

    Returns (x, y, own_pin, direction) or None if not decidable yet; ``direction`` is the outward
    normal of an IC pin (the part then goes out from that pin, not round the corner), else None.
    """
    nets = circuit.nets()
    if part.near:
        ref, _, pin = part.near.partition(".")
        if ref not in placed:
            return None
        other = circuit.parts[ref]
        direction = None
        if pin:
            nums = other.type.numbers_for(pin)
            ax, ay = pad_xy(other, placed[ref], nums[0])
            direction = outward(circuit, placed, ref, nums[0])
        else:
            ax, ay = placed[ref][0], placed[ref][1]
        # own pin: the one sharing a net with the target part, else pin 1
        own = next((n for n, net in part.conn.items() if any(r == ref for r, _ in nets.get(net, []))),
                   next(iter(part.conn)))
        return ax, ay, own, direction
    best = None
    for num, net in part.conn.items():
        if net in RAILS or net not in nets:
            continue
        others = [(r, n) for r, n in nets[net] if r != part.ref and r in placed]
        if not others:
            continue
        # prefer a pin of a major part; among those prefer the net with fewest pins (most specific)
        major = [(r, n) for r, n in others if r in majors]
        cand = major or others
        score = (0 if major else 1, len(nets[net]))
        if best is None or score < best[0]:
            r, n = cand[0]
            best = (score, r, n, num)
    if best is not None:
        _, r, n, own = best
        ax, ay = pad_xy(circuit.parts[r], placed[r], n)
        return ax, ay, own, (outward(circuit, placed, r, n) if r in majors else None)
    if any(net not in RAILS for net in part.conn.values() if net in nets):
        return None      # has a signal net whose neighbours are not placed yet: wait
    # all pins on rails: a decoupling part. Owner = the major part created most recently before it, same sheet.
    refs = list(circuit.parts)
    owner = None
    for ref in reversed(refs[:order_index]):
        if circuit.parts[ref].sheet == part.sheet and ref in majors and ref in placed:
            owner = ref
            break
    if owner is None:
        return None
    op = circuit.parts[owner]
    for num, net in part.conn.items():
        if net == "GND":
            continue
        pins = [n for n, onet in op.conn.items() if onet == net]
        if pins:
            # spread several capacitors over the owner's pins on that rail
            taken = _anchor.used.setdefault((owner, net), 0)
            _anchor.used[(owner, net)] += 1
            n = pins[taken % len(pins)]
            ax, ay = pad_xy(op, placed[owner], n)
            return ax, ay, num, outward(circuit, placed, owner, n)
    ax, ay = placed[owner][0], placed[owner][1]
    return ax, ay, next(iter(part.conn)), None


_anchor.used = {}


def auto_place(circuit, fixed, strict=True):
    """Place every part not in ``fixed`` next to its anchor pad.  Returns the full {ref: (x, y, rot)}."""
    _anchor.used = {}
    placed = dict(fixed)
    majors = set(fixed)
    boxes = [(part_box(circuit.parts[r], pos, RING.get(r, 0.05)), r) for r, pos in fixed.items()]
    for hx, hy in [(fixed[h][0], fixed[h][1]) for h in ("H1", "H2", "H3", "H4")]:
        boxes.append(((hx - HOLE_KEEPOUT, hy - HOLE_KEEPOUT, hx + HOLE_KEEPOUT, hy + HOLE_KEEPOUT), "hole"))
    for x0, y0, x1, y1, why in keepouts():
        boxes.append(((x0, y0, x1, y1), why))
    for b in label_boxes():
        boxes.append((b, "label"))
    todo = [(i, p) for i, p in enumerate(circuit.parts.values()) if p.ref not in placed]

    def is_decoupling(p):
        return all(net in RAILS for net in p.conn.values())

    # parts the circuit pins to a place go first (in the order the circuit lists them: most critical
    # first), then supply decoupling, then everything else
    todo.sort(key=lambda ip: (0 if ip[1].near else 1 if is_decoupling(ip[1]) else 2, ip[0]))
    progress = True
    failed = []
    while todo and progress:
        progress = False
        rest = []
        for idx, part in todo:
            anc = _anchor(circuit, part, placed, idx, majors)
            if anc is None:
                rest.append((idx, part))
                continue
            ax, ay, own, direction = anc
            spot = _find_spot(part, own, ax, ay, boxes, direction=direction)
            if spot is None and direction is not None:
                spot = _find_spot(part, own, ax, ay, boxes)        # nothing free on that side at all
            if spot is None:
                failed.append(part.ref)
                continue
            placed[part.ref] = spot
            boxes.append((part_box(part, spot, SMALL_MARGIN), part.ref))
            progress = True
        todo = rest
    if (todo or failed) and strict:
        raise RuntimeError("no free spot for: %s; no anchor for: %s" % (
            ", ".join(failed) or "-", ", ".join(p.ref for _, p in todo) or "-"))
    auto_place.unplaced = failed + [p.ref for _, p in todo]
    return placed


def _find_spot(part, own_pin, ax, ay, boxes, rmax=28.0, step=0.25, direction=None):
    """Nearest collision-free position (own pad as close as possible to the anchor).

    With ``direction`` the own pad must lie within 50 degrees of that direction from the anchor.
    """
    g = fpgeom.footprint(part.type.footprint)
    own = g.pad(own_pin)[0]
    best = None
    for rot in (0, 90, 180, 270):
        ox, oy = fpgeom.rotate(own[1], own[2], rot)       # own pad offset from the part origin
        r = 0.0
        found = None
        while r <= rmax and found is None:
            n = max(1, int(2 * math.pi * r / step))
            for i in range(n):
                a = 2 * math.pi * i / n
                if direction is not None and r > 0 and \
                        math.cos(a) * direction[0] + math.sin(a) * direction[1] < 0.64:
                    continue
                px, py = ax + r * math.cos(a), ay + r * math.sin(a)      # where the own pad would be
                x, y = round((px - ox) / 0.05) * 0.05, round((py - oy) / 0.05) * 0.05
                pos = (x, y, rot)
                box = part_box(part, pos, SMALL_MARGIN)
                if box[0] < 0.6 or box[1] < 0.6 or box[2] > BOARD_W - 0.6 or box[3] > BOARD_H - 0.6:
                    continue
                if any(overlap(box, b) for b, _ in boxes):
                    continue
                found = (r, pos)
                break
            r += step
        if found and (best is None or found[0] < best[0] - 1e-6):
            best = found
    return None if best is None else best[1]


def place(circuit, strict=True):
    return auto_place(circuit, fixed_positions(), strict)


# ------------------------------------------------------------------- silkscreen
# Reference designators stay off the silkscreen (the board is too dense for them, and the assembly
# house works from the placement file).  What is printed is what a person wiring the board needs.
# Texts for hand-placed parts have fixed positions, and the small parts are kept out from under them.
def fixed_labels():
    """(text, x, y, angle, size): centre position, KiCad text angle."""
    L = [
        ("VIN+", 5.2, 46.6, 0, 1.5), ("GND", 10.3, 3.15, 0, 1.5),
        ("BRK+", 85.3, 15.0, 0, 1.5), ("BRK-", 85.3, 25.0, 0, 1.5),
        ("THERM", 85.6, 10.65, 0, 1.0),
        ("FAN", 5.0, 56.9, 0, 1.0), ("E-STOP", 5.0, 69.9, 0, 1.0), ("CAN", 5.2, 82.8, 0, 1.0),
        ("SENSOR", 17.5, 99.3, 0, 1.0), ("ENCODER", 34.5, 99.3, 0, 1.0), ("LOAD CELL", 51.5, 99.3, 0, 1.0),
        ("I2C", 66.6, 99.0, 0, 1.0),
        ("USB MOTOR", 83.3, 102.0, 0, 1.0), ("USB RADIO", 91.9, 88.0, 90, 1.0),
        ("BOOT", 76.5, 77.2, 0, 1.0), ("ESP BOOT", 86.0, 92.3, 0, 1.0),
        ("SWD", 54.6, 59.3, 0, 1.0),
    ]
    for k, x in enumerate(PHASES):
        L.append((x, pcell(k)["xb"] - 5.35, Y_PHPAD, 0, 1.8))
    jx, jy = fixed_positions()["J21"][:2]
    for i, name in enumerate(("3V3", "DIO", "CLK", "RST", "GND")):      # pin names of the programming header
        L.append((name, jx + 2.54 * i, jy + 2.6, 0, 0.8))
    return L


def text_box(text, x, y, angle, size):
    """Area reserved for a silkscreen text (KiCad stroke font, generous)."""
    w, h = len(text) * size * 0.95 + 0.3, size * 1.35
    if angle in (90, 270):
        w, h = h, w
    return (x - w / 2, y - h / 2, x + w / 2, y + h / 2)


def label_boxes():
    return [text_box(*lab) for lab in fixed_labels()]


def labels(circuit, placed):
    """All silkscreen texts: list of dict(text, x, y, angle, size).

    The LEDs are auto-placed, so their texts are too: each goes to the nearest free spot beside its
    LED, clear of every part outline, mounting hole and other text.
    """
    out = [dict(text=t, x=x, y=y, angle=a, size=sz) for t, x, y, a, sz in fixed_labels()]
    obstacles = [part_box(circuit.parts[r], pos, 0.15) for r, pos in placed.items()] + label_boxes()
    for h in ("H1", "H2", "H3", "H4"):
        hx, hy = placed[h][0], placed[h][1]
        obstacles.append((hx - HOLE_KEEPOUT, hy - HOLE_KEEPOUT, hx + HOLE_KEEPOUT, hy + HOLE_KEEPOUT))

    def free(box):
        if box[0] < 0.6 or box[1] < 0.6 or box[2] > BOARD_W - 0.6 or box[3] > BOARD_H - 0.6:
            return False
        return not any(overlap(box, o) for o in obstacles)

    def put(anchor, text, size, reach):
        ax0, ay0, ax1, ay1 = anchor
        cx, cy = (ax0 + ax1) / 2, (ay0 + ay1) / 2
        d = 0.0
        while d <= reach:
            cands = []
            for angle in (0, 90):
                b = text_box(text, 0, 0, angle, size)
                bw, bh = b[2] - b[0], b[3] - b[1]
                for sl in [0.0] + [sgn * k * 0.5 for k in range(1, 5) for sgn in (1, -1)]:
                    cands.append((abs(sl), angle, cx + sl, ay0 - d - bh / 2))     # above
                    cands.append((abs(sl), angle, cx + sl, ay1 + d + bh / 2))     # below
                    cands.append((abs(sl), angle, ax0 - d - bw / 2, cy + sl))     # left
                    cands.append((abs(sl), angle, ax1 + d + bw / 2, cy + sl))     # right
            for _, angle, x, y in sorted(cands):
                box = text_box(text, x, y, angle, size)
                if free(box):
                    obstacles.append(box)
                    out.append(dict(text=text, x=round(x, 3), y=round(y, 3), angle=angle, size=size))
                    return True
            d += 0.25
        return False

    missing = []
    for ref, part in circuit.parts.items():
        if part.type.key.startswith("LED") and ref in placed:
            if not put(part_box(part, placed[ref]), str(part.value), 0.8, 4.0):
                missing.append(ref)
    put((20.0, 95.0, 30.0, 97.0), "cmdrive r1", 1.0, 40.0)
    labels.missing = missing
    return out
