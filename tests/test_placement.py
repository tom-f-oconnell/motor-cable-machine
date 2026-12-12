"""Placement and copper geometry: things that are cheap to check here and expensive to discover on
an assembled board (connectors facing the wrong way, vias in pads, copper under the antenna)."""
import math

import pytest

from cmdrive import fpgeom
from cmdrive import placement as PL

EDGE_CONNECTORS = {"J5": "top", "J6": "left", "J33": "left", "J22": "left", "J23": "bottom", "J30": "bottom",
                   "J31": "bottom", "J32": "bottom", "J20": "bottom", "J40": "right"}


def edge_distance(side, x, y):
    return {"top": y, "left": x, "bottom": PL.BOARD_H - y, "right": PL.BOARD_W - x}[side]


def pad_boxes(circuit, placed, ref):
    """[(number, kind, net, (x0, y0, x1, y1))] of a part's pads on the board."""
    part = circuit.parts[ref]
    g = fpgeom.footprint(part.type.footprint)
    rot = placed[ref][2]
    out = []
    for num, x, y, w, h, kind, layers, drill in g.pads:
        bx, by = PL.to_board(placed[ref], x, y)
        if round(rot) % 180 == 90:
            w, h = h, w
        out.append((num, kind, part.conn.get(num), (bx - w / 2, by - h / 2, bx + w / 2, by + h / 2)))
    return out


def inside(poly, x, y):
    n, hit = len(poly), False
    for i in range(n):
        (x0, y0), (x1, y1) = poly[i], poly[(i + 1) % n]
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            hit = not hit
    return hit


def test_every_part_is_placed_on_the_board(circuit, placed):
    assert set(placed) == set(circuit.parts)
    for ref, pos in placed.items():
        b = PL.part_box(circuit.parts[ref], pos)
        # the USB-C receptacles are made to stick out 1.1 mm past the edge; nothing else may
        over = 1.2 if circuit.parts[ref].type.key == "USB_C" else 0.0
        assert b[0] >= -over and b[1] >= -over and b[2] <= PL.BOARD_W + over and b[3] <= PL.BOARD_H + over, ref


ROUND = ("WIREPAD", "WIREPAD_S", "HOLE_M3", "FIDUCIAL")      # parts whose outline is a circle


def outlines_collide(circuit, placed, a, b, tol=1e-6):
    """Outline overlap of two parts: circles for the round ones, boxes for the rest."""
    def shape(ref):
        box = PL.part_box(circuit.parts[ref], placed[ref])
        if circuit.parts[ref].type.key in ROUND:
            return ("circle", placed[ref][0], placed[ref][1], (box[2] - box[0]) / 2)
        return ("box",) + box

    sa, sb = shape(a), shape(b)
    if sa[0] == "box" and sb[0] == "box":
        return (sa[1] < sb[3] - tol and sb[1] < sa[3] - tol and sa[2] < sb[4] - tol and sb[2] < sa[4] - tol)
    if sa[0] == "circle" and sb[0] == "circle":
        return math.hypot(sa[1] - sb[1], sa[2] - sb[2]) < sa[3] + sb[3] - tol
    circle, box = (sa, sb) if sa[0] == "circle" else (sb, sa)
    nx = min(max(circle[1], box[1]), box[3])
    ny = min(max(circle[2], box[2]), box[4])
    return math.hypot(circle[1] - nx, circle[2] - ny) < circle[3] - tol


def test_no_two_parts_overlap(circuit, placed):
    refs = list(placed)
    boxes = {r: PL.part_box(circuit.parts[r], placed[r]) for r in refs}
    clashes = []
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            if {a[:2], b[:2]} == {"NT", "RS"}:
                continue                      # sense taps sit on the shunt pads by design
            if PL.overlap(boxes[a], boxes[b]) and outlines_collide(circuit, placed, a, b):
                clashes.append((a, b))
    assert clashes == []


@pytest.mark.parametrize("ref,side", sorted(EDGE_CONNECTORS.items()))
def test_edge_connector_opens_outwards(circuit, placed, ref, side):
    """The mating face is on the side of the retaining pads (wire-to-board headers) or of the shell
    tabs' far end (USB-C); the signal pads are at the back.  So the signal pads must be the ones
    further from the board edge."""
    part = circuit.parts[ref]
    signal, retain = [], []
    for num, kind, net, box in pad_boxes(circuit, placed, ref):
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        name = part.type.pins.get(num, "")
        if kind == "np_thru_hole":
            continue
        is_retaining = name in ("MP", "SHELL", "EP", "SH") or kind == "thru_hole"
        (retain if is_retaining else signal).append(edge_distance(side, cx, cy))
    assert signal and retain, "could not tell signal from retaining pads on " + ref
    assert min(signal) > sum(retain) / len(retain), "%s faces into the board" % ref
    # and the part really is at that edge
    assert min(retain) < 4.0


def test_radio_antenna_points_off_the_board_with_nothing_under_it(circuit, placed):
    x0, y0, x1, y1 = next(k[:4] for k in PL.keepouts() if k[4] == "antenna")
    assert x1 >= PL.BOARD_W                         # the keep-out runs to the edge
    for ref, pos in placed.items():
        if ref == "U3":
            continue
        assert not PL.overlap(PL.part_box(circuit.parts[ref], pos), (x0, y0, x1, y1)), ref
    for z in PL.zones():
        if z["prio"] >= 20:
            xs, ys = [p[0] for p in z["pts"]], [p[1] for p in z["pts"]]
            assert not PL.overlap((min(xs), min(ys), max(xs), max(ys)), (x0, y0, x1, y1)), z["name"]
    # the module's pad field lies outside the keep-out, its antenna end inside
    pads = pad_boxes(circuit, placed, "U3")
    assert all(not PL.overlap(b, (x0, y0, x1, y1)) for _, _, _, b in pads)


def test_power_zones_of_different_nets_keep_apart():
    zones = [z for z in PL.zones() if z["prio"] >= 20]

    def box(z):
        xs, ys = [p[0] for p in z["pts"]], [p[1] for p in z["pts"]]
        return (min(xs), min(ys), max(xs), max(ys))

    # polygons here are rectangles or rectilinear, so corner-in-polygon tests are enough
    for i, a in enumerate(zones):
        for b in zones[i + 1:]:
            if a["net"] == b["net"] or not set(a["layers"]) & set(b["layers"]):
                continue
            if not PL.overlap(box(a), box(b)):
                continue
            pts_a_in_b = [p for p in a["pts"] if inside(b["pts"], p[0] + 1e-6, p[1] + 1e-6)]
            pts_b_in_a = [p for p in b["pts"] if inside(a["pts"], p[0] + 1e-6, p[1] + 1e-6)]
            assert not pts_a_in_b and not pts_b_in_a, (a["name"], b["name"])


def test_stitching_vias_sit_in_their_own_copper_and_not_in_pads(circuit, placed):
    zones = PL.zones()
    pads = [(ref, num, net, box) for ref in placed for num, kind, net, box in pad_boxes(circuit, placed, ref)]
    vias = PL.stitching()
    assert len(vias) > 100
    for x, y, net, d, drill in vias:
        r = d / 2
        top = [z for z in zones if "F.Cu" in z["layers"] and z["prio"] >= 20 and inside(z["pts"], x, y)]
        if net == "GND":
            assert all(z["net"] == "GND" for z in top), (x, y)
        else:
            assert top and all(z["net"] == net for z in top), "via %s at %.1f, %.1f is outside its zone" % (net, x, y)
            lower = [z for z in zones if "In2.Cu" in z["layers"] and z["prio"] >= 20 and inside(z["pts"], x, y)]
            assert lower and all(z["net"] == net for z in lower), "nothing to stitch to under %.1f, %.1f" % (x, y)
        for ref, num, pnet, b in pads:
            near = b[0] - r < x < b[2] + r and b[1] - r < y < b[3] + r
            if not near:
                continue
            exposed_pad = ref == "U2" and net == "GND" and pnet == "GND"       # thermal vias in the driver's pad
            assert exposed_pad, "via %s at %.1f, %.1f touches pad %s.%s" % (net, x, y, ref, num)
    # no two holes closer than the fab's 0.25 mm web... with margin
    for i, a in enumerate(vias):
        for b in vias[i + 1:]:
            gap = math.hypot(a[0] - b[0], a[1] - b[1]) - (a[4] + b[4]) / 2
            assert gap > 0.4, (a, b)


def test_labels_are_clear_of_parts_and_each_other(circuit, placed):
    labels = PL.labels(circuit, placed)
    assert PL.labels.missing == []
    boxes = [PL.text_box(l["text"], l["x"], l["y"], l["angle"], l["size"]) for l in labels]
    pad = 0.15                              # the reserved boxes include this much margin on every side
    for i, a in enumerate(boxes):
        assert a[0] > 0.5 and a[1] > 0.5 and a[2] < PL.BOARD_W - 0.5 and a[3] < PL.BOARD_H - 0.5, labels[i]
        ink = (a[0] + pad, a[1] + pad, a[2] - pad, a[3] - pad)
        for j in range(i + 1, len(boxes)):
            assert not PL.overlap(ink, boxes[j]), (labels[i]["text"], labels[j]["text"])
    # pads are what must stay free of ink
    for ref in placed:
        for num, kind, net, pb in pad_boxes(circuit, placed, ref):
            for lab, b in zip(labels, boxes):
                assert not PL.overlap(pb, b), "%s lies on pad %s.%s" % (lab["text"], ref, num)
    texts = [l["text"] for l in labels]
    for must in ("VIN+", "GND", "BRK+", "BRK-", "A", "B", "C", "E-STOP", "SWD", "POWER", "FAULT"):
        assert must in texts


def test_sense_taps_straddle_the_inner_edge_of_the_shunt_pads(circuit, placed):
    for k in range(3):
        shunt = {num: box for num, kind, net, box in pad_boxes(circuit, placed, "RS%d" % (k + 1))}
        for tap_ref in ("NT%d" % (2 * k + 1), "NT%d" % (2 * k + 2)):
            tap = {num: (net, box) for num, kind, net, box in pad_boxes(circuit, placed, tap_ref)}
            power_net, power_box = tap["1"]
            sense_net, sense_box = tap["2"]
            # pad 1 overlaps the shunt pad of its own net and no other
            hits = [n for n, b in shunt.items() if PL.overlap(power_box, b)]
            assert len(hits) == 1 and circuit.parts["RS%d" % (k + 1)].conn[hits[0]] == power_net
            # pad 2 (the sense net) keeps clear of every shunt pad
            for b in shunt.values():
                grown = (b[0] - 0.25, b[1] - 0.25, b[2] + 0.25, b[3] + 0.25)
                assert not PL.overlap(sense_box, grown)


def test_small_parts_stay_out_of_the_power_stage(circuit, placed):
    fixed = PL.fixed_positions()
    blocked = [k for k in PL.keepouts() if k[4] != "antenna"]
    for ref, pos in placed.items():
        if ref in fixed:
            continue
        b = PL.part_box(circuit.parts[ref], pos)
        for x0, y0, x1, y1, why in blocked:
            assert not PL.overlap(b, (x0, y0, x1, y1)), "%s is in the %s area" % (ref, why)


# ------------------------------------------------------------------ layout hygiene
def pad_distance(circuit, placed, ref_a, net_a, ref_b, net_b=None):
    """Smallest centre distance between pads of two parts on the given nets."""
    best = 1e9
    for na, neta in circuit.parts[ref_a].conn.items():
        if neta != net_a:
            continue
        ax, ay = PL.pad_xy(circuit.parts[ref_a], placed[ref_a], na)
        for nb, netb in circuit.parts[ref_b].conn.items():
            if netb != (net_b or net_a):
                continue
            bx, by = PL.pad_xy(circuit.parts[ref_b], placed[ref_b], nb)
            best = min(best, math.hypot(ax - bx, ay - by))
    return best


def test_every_supply_pin_has_a_capacitor_close_by(circuit, placed):
    rails = {"+3V3", "+3V3A", "+3V3E", "+5V", "+12V", "VBUS_F", "LC_EXC", "DVDD", "VGLS", "VCP", "VCAP1", "VCAP2"}
    nets = circuit.nets()
    limit = {"U1": 4.5, "U4": 2.5, "U5": 2.5}          # MCU and switching regulators; the rest: 9 mm
    for ref, part in circuit.parts.items():
        if not ref.startswith("U"):
            continue
        for num, net in part.conn.items():
            if net not in rails:
                continue
            px, py = PL.pad_xy(part, placed[ref], num)
            d = min(math.hypot(px - PL.pad_xy(circuit.parts[r], placed[r], n)[0],
                               py - PL.pad_xy(circuit.parts[r], placed[r], n)[1])
                    for r, n in nets[net] if r.startswith("C"))
            # VBAT only feeds the backup domain (it is tied to 3.3 V here): no fast currents
            lim = 9.0 if part.type.pins[num] == "VBAT" else limit.get(ref, 9.0)
            assert d <= lim, "%s %s (%s): nearest capacitor %.1f mm away" % (ref, part.type.pins[num], net, d)


@pytest.mark.parametrize("u,cin,cboot,tag", [("U4", "C150", "C153", "12"), ("U5", "C160", "C163", "5")])
def test_buck_converter_hot_loop_is_tight(circuit, placed, u, cin, cboot, tag):
    # input capacitor across VIN and GND on the same side of the IC, bootstrap capacitor at its pins
    assert pad_distance(circuit, placed, u, "VBUS_F", cin) < 2.5
    gnd_pin1 = PL.pad_xy(circuit.parts[u], placed[u], "1")
    cx, cy = PL.pad_xy(circuit.parts[cin], placed[cin], "2")
    assert math.hypot(gnd_pin1[0] - cx, gnd_pin1[1] - cy) < 2.5
    assert pad_distance(circuit, placed, u, "SW" + tag, cboot) < 2.5
    assert pad_distance(circuit, placed, u, "BST" + tag, cboot) < 3.6
    # the switch node goes straight to the inductor
    ind = "L101" if tag == "12" else "L102"
    assert pad_distance(circuit, placed, u, "SW" + tag, ind) < 6.0


def test_crystal_and_its_capacitors_sit_at_the_oscillator_pins(circuit, placed):
    assert pad_distance(circuit, placed, "U1", "OSC_IN", "Y1") < 5.0
    assert pad_distance(circuit, placed, "U1", "OSC_OUT", "Y1") < 7.0
    assert pad_distance(circuit, placed, "Y1", "OSC_IN", "C411") < 3.5
    assert pad_distance(circuit, placed, "Y1", "OSC_OUT", "C412") < 3.5


def test_gate_driver_supply_capacitors_are_at_their_pins(circuit, placed):
    nets = circuit.nets()
    for net, lim in (("CPH", 4.5), ("CPL", 4.5), ("VCP", 5.5), ("DVDD", 5.5), ("VGLS", 5.5)):
        caps = [r for r, _ in nets[net] if r.startswith("C")]
        assert caps and min(pad_distance(circuit, placed, "U2", net, cref) for cref in caps) < lim, net
    for x in "ABC":       # amplifier input filters at the driver, not at the shunts
        caps = [r for r, _ in nets["SP" + x] if r.startswith("C")]
        assert min(pad_distance(circuit, placed, "U2", "SP" + x, cref) for cref in caps) < 7.0
