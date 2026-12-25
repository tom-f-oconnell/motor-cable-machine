"""The electronics enclosure (mech/cablemech/enclosure.py): the layout, the holes in the plate, the
cover, and the checks that are meant to catch a parameter that no longer fits.  Tests that need the
CAD tools are skipped until `make mech` has installed them."""
import math

import pytest

pytest.importorskip("cad_build", reason="CAD tools not installed (run: make mech)")
pytest.importorskip("build123d", reason="CAD tools not installed (run: make mech)")

from cablemech import assembly as A  # noqa: E402
from cablemech import bom, drawings, verify  # noqa: E402
from cablemech import electronics as X  # noqa: E402
from cablemech import enclosure as E  # noqa: E402
from cablemech.params import Params  # noqa: E402


@pytest.fixture(scope="module")
def p():
    return Params().validate()


@pytest.fixture(scope="module")
def P(p):
    return E.plan(p)


def by_name(results):
    return {r.name: r for r in results}


# ---------------------------------------------------------------------------------------------
# layout
def test_layout_adds_up(p, P):
    e, s, c = p.enclosure, p.supply, p.controller
    # across: gap, lane, channel, supply, gap
    assert P.inner_w == pytest.approx(e.gap_left + e.lane + e.channel + s.width + e.gap_right) == pytest.approx(232.0)
    assert (P.psu_x0, P.psu_x1) == pytest.approx((98.0, 222.0))
    # up the lane nothing overlaps, in the order motor leads, controller, joint block, board
    assert e.zone_junction == P.ctrl_y0 < P.ctrl_y1 < P.block_y0 < P.block_y1 < P.tray_y0 < P.tray_y1 <= P.inner_l - E.END_GAP
    assert P.ctrl_y1 - P.ctrl_y0 == c.length
    assert P.block_y0 - P.ctrl_y1 == pytest.approx(e.bay_slack + e.lead_room)
    # the supply stands on the mains zone, and the resistor's compartment is above it
    assert P.psu_y0 == e.zone_mains and P.psu_y1 < P.comp_y0 < P.thermo_y < P.res_y
    assert P.inner_l == 364.0
    assert E.cover_box(p) == pytest.approx((-3.0, 235.0, -3.0, 367.0))
    assert E.plate(p).size == pytest.approx((242.0, 430.0))


def test_supply_is_placed_as_its_data_sheet_draws_it(p, P):
    """Terminals at the bottom and the fan to the front puts AC line on the right, +V towards the
    middle, and the fan at the top on the side of the +V terminals."""
    xs = [E.terminal_x(p, n) for n in range(1, 10)]
    assert xs == sorted(xs, reverse=True) and xs[0] == pytest.approx(P.psu_x1 - 11.0) and xs[0] - xs[1] == pytest.approx(9.5)
    assert xs[8] == pytest.approx(P.psu_mid - 25.0)                          # +V at the far end is level with a row of base holes
    assert P.mains_x == pytest.approx(E.terminal_x(p, 2))                    # the cord comes up under L, N and earth
    assert P.fan_y == pytest.approx(P.psu_y1 - 50.0) and P.fan_x - P.psu_x0 < P.psu_x1 - P.fan_x
    holes = E.supply_holes(p)
    assert sorted({x for x, _ in holes}) == pytest.approx([P.psu_mid - 25.0, P.psu_mid + 25.0])
    assert sorted({y for _, y in holes}) == pytest.approx([P.psu_y0 + 33.5, P.psu_y0 + 183.5])


def test_a_longer_controller_makes_a_longer_box():
    q = Params.load(None, ["controller.length=130"])
    Q = E.plan(q)
    assert Q.inner_l == 389.0 and Q.ctrl_y1 - Q.ctrl_y0 == 130.0
    assert Q.psu_y1 == E.plan(Params()).psu_y1                               # the supply stays where it was
    # a short one changes nothing: the supply and the resistor above it decide the length
    assert E.plan(Params.load(None, ["controller.length=85"])).inner_l == 364.0


def test_bad_values_are_refused():
    for bad in ("enclosure.gap_right=5", "controller.width=70", "board.tallest=40", "enclosure.height=43", "enclosure.ear=20",
                "supply.screw_depth_max=1", "controller.bar_from_end=100", "resistor.overall=130"):
        with pytest.raises(ValueError):
            Params.load(None, [bad])


def test_which_controllers_fit(p):
    fits = {name: not E.controller_fit(p, size) for name, size in E.CONTROLLERS.items()}
    assert fits == {"Flipsky 75100 Pro V2.0": True, "Flipsky 75100 with aluminium PCB (V2.0)": True,
                    "Flipsky 75200 Pro V2.0": False, "Makerbase MKSESC 75200 V2": False}
    why = " ".join(E.controller_fit(p, E.CONTROLLERS["Flipsky 75200 Pro V2.0"]))
    assert "long" in why and "wide" in why and "high" in why
    # the larger class goes in once the parameters say so (and the cover then needs a wider bed)
    big = Params.load(None, ["controller.length=130", "controller.width=67.7", "controller.height=28.1", "enclosure.lane=90", "printer.bed_x=260"])
    assert not E.controller_fit(big, E.CONTROLLERS["Makerbase MKSESC 75200 V2"])
    assert all(r.ok for r in verify.check_enclosure(big))
    assert E.cover_box(big)[1] - E.cover_box(big)[0] == 248.0


# ---------------------------------------------------------------------------------------------
# the plate and its screws
def test_holes_in_the_plate(p, P):
    holes = E.holes(p)
    count = {}
    for h in holes:
        count[h.what.split(",")[0]] = count.get(h.what.split(",")[0], 0) + 1
    assert count == {"cover": 8, "supply": 4, "controller bar": 2, "brake resistor": 4, "thermostat": 2, "bridge": 1, "board tray": 2,
                     "joint block": 1, "cable clamp": 3, "earth": 1, "rack clamp": 4, "wall": 4}
    assert len(holes) == len(E.plate(p).holes) == 36
    # tapped holes are drawn as their tap drills, plain ones at size
    assert {h.drill for h in holes if h.thread == "M4"} == {3.3} and {h.drill for h in holes if h.thread == "M3"} == {2.5}
    assert {h.drill for h in holes if h.what == "rack clamp"} == {11.0}
    # every hole is on the plate, and the mounting holes are in the ears, outside the cover
    x0, x1, y0, y1 = E.plate_box(p)
    cx0, cx1, cy0, cy1 = E.cover_box(p)
    for h in holes:
        assert x0 + h.drill < h.x < x1 - h.drill and y0 + h.drill < h.y < y1 - h.drill, h
        outside = h.y < cy0 or h.y > cy1
        assert outside == (h.what in ("rack clamp", "wall")), h
    assert not E.plate(p).problems(web=3.0)
    # the resistor's four holes, as its data sheet has them
    res = [h for h in holes if h.what == "brake resistor"]
    assert max(h.x for h in res) - min(h.x for h in res) == pytest.approx(35.0) and max(h.y for h in res) - min(h.y for h in res) == pytest.approx(37.0)


def test_screw_lengths(p, P):
    e, s = p.enclosure, p.supply
    t = e.plate_thickness
    # into the supply: as long as its 3 mm allows, with a washer under the head
    assert P.supply_screw == 8.0
    assert 2.0 <= P.supply_screw - t - E.WASHER <= s.screw_depth_max
    thin = E.plan(Params.load(None, ["enclosure.plate_thickness=3.2"]))
    assert thin.supply_screw == 6.0
    # through the cover's bosses, at least 3 mm into the plate
    assert P.cover_screw == 55.0 and P.cover_screw - (e.height + e.front + E.WASHER) >= E.ENGAGE_MIN
    # studs: flush with the back of the plate, a nut and a millimetre above the bar, and under the cover
    assert P.stud_length == 45.0
    assert P.stud_length - t <= e.height - 2.0
    # nothing that screws into the plate where it lies on the upright is longer than the plate is thick
    a, b = E.tube_strip(p)
    under = [h for h in E.holes(p) if h.thread and a <= h.x <= b and 0 < h.y < P.inner_l]
    assert {h.what for h in under} >= {"board tray", "joint block", "controller bar", "cable clamp, motor", "cable clamp, signal"}
    assert all(0 < h.depth <= t for h in under), [(h.what, h.depth) for h in under]


def test_rack_and_wall_mounting(p, P):
    from cablemech import layout as LY

    L = LY.layout(p)
    # the same clamp as the motor's: bolt spacing, back bar and bolt length
    assert 2 * P.clamp_dx == pytest.approx(L.clamp_y1 - L.clamp_y0) == pytest.approx(89.2)
    assert X.clamp_bolt_length(p) == L.clamp_bolt_length == 110.0
    bars = X.back_bars(p)
    assert len(bars) == 2 and all(b.size == pytest.approx((L.back_bar_length, p.cradle.plate_width)) and not b.problems(web=9.5) for b in bars)
    # the upright is behind the controller
    a, b = E.tube_strip(p)
    assert a <= P.lane_mid - p.controller.width / 2 + 3.0 and b >= P.lane_mid + p.controller.width / 2 - 3.0
    # a 2 in upright moves the wood screw to the other side of the clamp bolt, and everything still passes
    narrow = Params.load(None, ["rack.tube_width=50.8", "rack.tube_depth=50.8"])
    N = E.plan(narrow)
    assert N.wall_x0 > N.tube_x + N.clamp_dx and P.wall_x0 < P.tube_x + P.clamp_dx
    assert all(r.ok for r in verify.check_enclosure(narrow)), [r.line() for r in verify.check_enclosure(narrow) if not r.ok]
    stress, tension = E.ear_stress(p)
    assert tension == pytest.approx(4000.0) and stress == pytest.approx(4000.0 * 6.5 / (60 * 4.76**2 / 6))


# ---------------------------------------------------------------------------------------------
# the cover and the printed parts
def test_cover_halves_print_without_support(p, P):
    from cad_build import checks

    whole = 0.0
    for which in ("lower", "upper"):
        half = E.cover_print(p, which)
        assert not checks.solid_problems(half)
        bb = half.bounding_box()
        assert (bb.size.X, bb.size.Z) == pytest.approx((238.0, 49.0)) and bb.size.Y == pytest.approx(185.0 - E.SPLIT_GAP / 2, abs=0.01)
        assert bb.size.X <= p.printer.bed_x - 10 and bb.size.Y <= p.printer.bed_y - 10
        oh = checks.overhangs(half)
        assert oh.steep_area == 0.0 and oh.roof_area == 0.0 and oh.bed_area > 30000
        whole += half.volume
    assert whole == pytest.approx(E.cover(p).volume - _slab(p), rel=1e-4)


def _slab(p):
    """Volume of cover lost to the gap between the halves: two walls and the front, SPLIT_GAP long."""
    e = p.enclosure
    x0, x1, _, _ = E.cover_box(p)
    return E.SPLIT_GAP * ((x1 - x0) * (e.height + e.front) - (x1 - x0 - 2 * e.wall) * e.height)


def test_vents_and_openings(p, P):
    e, s = p.enclosure, p.supply
    slots = E.front_slots(p)
    assert len(slots) > 50 and all(d - c == pytest.approx(e.vent) for _, _, c, d in slots)
    # none under the ribs along the split, and all inside the cover
    for a, b, c, d in slots:
        assert not (c < P.split_y + E.RIB_THICKNESS + 0.5 and d > P.split_y - E.RIB_THICKNESS - 0.5)
        assert 2.0 < a < b < P.inner_w - 2.0 and 2.0 < c < d < P.inner_l - 2.0
    # the grille's bars end inside the fan's circle
    grille = [q for q in slots if abs((q[2] + q[3]) / 2 - P.fan_y) < s.fan_diameter / 2 and abs((q[0] + q[1]) / 2 - P.fan_x) < 1e-6]
    assert len(grille) >= 6
    for a, b, c, d in grille:
        assert all(math.hypot(x - P.fan_x, y - P.fan_y) <= s.fan_diameter / 2 for x in (a, b) for y in (c, d))
    # slots in the side walls keep clear of the screw bosses
    ys = [y for pts in E.bosses(p).values() for _, y in pts]
    for side, rows in E.wall_slots(p).items():
        assert len(rows) >= 6, side
        assert all(abs(y - b) > E.BOSS + e.vent / 2 for y in rows for b in ys)
    # each cable has an opening wider than itself, and its clamp's screw beside it
    for name, x, d, sx in E.cables(p):
        w, h = E.cable_slot(d)
        assert w > d and h > d and abs(sx - x) > d / 2 + 4.0, name


def test_small_printed_parts(p, P):
    from cad_build import checks

    b = p.board
    tray = E.tray(p)
    bb = tray.bounding_box()
    assert (bb.size.Y, bb.size.Z) == pytest.approx((b.length + 2 * (E.TRAY_CLEAR + E.TRAY_RIM), P.board_z + b.thickness + 1.0))
    # the board drops into the tray, and its solder side stays clear of the tray and of the heads of its screws
    assert checks.overlap_volume(X.tray(p), X.board(p)) < 0.01
    head_top = E.TRAY_UNDER_HEAD + 3.1
    assert P.board_z - b.underside - head_top > 0.5
    # four lever connectors drop into the joint block, and the cap lies on them
    block = X.joint_block(p)
    for c in X.connectors(p):
        assert checks.overlap_volume(block, c) < 0.01
    assert len(E.pockets()) == 4 and {s for _, _, s in E.pockets()} == {-1, 1}
    for name in ("board_tray", "joint_block", "joint_cap", "wall_spacer"):
        oh = checks.overhangs(A.part(p, name))
        assert oh.steep_area == 0.0 and oh.roof_area == 0.0, name


def test_cover_clears_what_is_under_it(p):
    """The parts that come nearest the cover: supply (fan duct), brake resistor (partitions), cables (openings)."""
    from cad_build import checks

    parts = {q.name: q for q in A.enclosure_group(p, wires=False)}
    for name in ("supply", "brake_resistor", "thermostat", "clamp_board", "controller_bar", "cable_mains", "cable_motor", "cable_signal", "stud_1", "enclosure_plate"):
        for half in ("cover_lower", "cover_upper"):
            assert checks.overlap_volume(parts[half].shape, parts[name].shape) < 0.05, (half, name)


def test_checks_catch_a_controller_that_is_too_tall():
    tall = Params.load(None, ["controller.height=33"])
    results = by_name(verify.check_enclosure(tall))
    assert not results["enclosure: controller in its bay"].ok and not results["enclosure: height under the cover"].ok
    assert results["enclosure: screws into the supply"].ok


def test_checks_catch_a_plate_too_thin_for_its_screws():
    thin = Params.load(None, ["enclosure.plate_thickness=3.2"])
    results = by_name(verify.check_enclosure(thin))
    assert not results["enclosure: flat on the upright"].ok and "board tray" in results["enclosure: flat on the upright"].detail
    assert not results["load: enclosure ear under a clamp bolt"].ok
    assert results["enclosure: screws into the supply"].ok                    # a shorter screw is chosen for those


def test_checks_catch_a_cover_too_big_for_the_bed():
    wide = Params.load(None, ["enclosure.lane=90", "controller.width=67.7"])
    part = A.part(wide, "cover_lower")
    bb = part.bounding_box()
    assert bb.size.X == pytest.approx(248.0) and bb.size.X > wide.printer.bed_x - 10


# ---------------------------------------------------------------------------------------------
# heat, parts list, drawings
def test_heat_estimates(p):
    h = E.heat(p)
    assert h.plate_mass == pytest.approx(0.242 * 0.430 * 0.00476 * 2700, rel=1e-6)
    assert h.capacity == pytest.approx(h.plate_mass * 896)
    assert 0.3 < h.to_air_wall < 0.8 < h.to_air_rack < 2.0                       # the upright roughly doubles it
    for mount in ("wall", "rack"):
        assert h.rise(mount, 30.0) == pytest.approx(2 * h.rise(mount, 15.0))
        assert h.rise(mount, 15.0, 600.0) < h.rise(mount, 15.0, 2700.0) < 15.0 / (h.to_air_wall if mount == "wall" else h.to_air_rack)
    assert h.rise("rack", 15.0) < h.rise("wall", 15.0) < E.RISE_LIMIT
    assert h.rise("wall", E.AVERAGE_HARD) + E.ROOM > 80.0 > h.rise("rack", E.AVERAGE_HARD) + E.ROOM
    assert h.steady("wall", 35.0) == pytest.approx(35.0 * h.to_air_wall)


def test_parts_list(p, P):
    items = bom.hardware_enclosure(p)
    text = " | ".join(i for i, _, _ in items)
    assert "M4 x 55" in text and "M4 x 8 pan head screw with washer" in text and "45 mm long" in text and "M4 x 20" in text
    assert sum(q for i, q, _ in items if i.startswith("M4 x 6 ")) == 5
    assert [q for i, q, _ in bom.hardware_enclosure_rack(p)] == [2, 2, 4] and "M10 x 110" in bom.hardware_enclosure_rack(p)[2][0]
    assert "2\"" in bom.hardware_enclosure_wall(p)[0][0]
    assert "242 x 430" in bom.sheet(p)[0][1] and "84 x 20" in bom.sheet(p)[0][1]
    # the table of holes covers every hole once
    rows = E.hole_table(p)
    assert sum(n for _, n, _, _, _ in rows) == 36
    cover = next(r for r in rows if r[0] == "cover")
    assert cover[1] == 8 and cover[2] == "M4 tapped" and cover[3].startswith("8.5, 36.5")


def test_aluminium_drawings(p, tmp_path):
    made = drawings.write(p, tmp_path, "aluminium")
    assert {m.name for m in made} == {f"{n}.{e}" for n in ("enclosure_plate", "controller_bar") for e in ("dxf", "svg")}
    plate = drawings.read_back(tmp_path / "enclosure_plate.dxf")
    assert plate["units"] == 4 and plate["size"] == pytest.approx((242.0, 430.0), abs=0.01) and plate["kinds"] == {"LINE": 4, "CIRCLE": 36}
    import ezdxf

    radii = sorted(round(e.dxf.radius, 3) for e in ezdxf.readfile(str(tmp_path / "enclosure_plate.dxf")).modelspace() if e.dxftype() == "CIRCLE")
    assert radii.count(1.65) == 21 and radii.count(1.25) == 2 and radii.count(2.1) == 1 and radii.count(2.25) == 4 and radii.count(5.5) == 4 and radii.count(2.75) == 4
    for r in verify.check_drawings(p, tmp_path, "aluminium"):
        assert r.ok, r.line()


# ---------------------------------------------------------------------------------------------
# whole assemblies
@pytest.mark.slow
def test_nothing_overlaps_in_the_enclosure(p):
    for r in verify.check_enclosure_interference(p):
        assert r.ok, r.line()
    assert all(r.ok for r in verify.check_enclosure(p))


@pytest.mark.slow
def test_enclosure_above_the_motor_touches_nothing(p):
    """On the face of the upright opposite the motor, far enough above its clamp for the cables to curve away."""
    from cad_build import checks

    group = A.machine_group(p)
    box = [q for q in group if q.name.startswith(("enclosure", "cover", "cable"))]
    rest = [q for q in group if q not in box and q.name != "cord_wound"]
    assert len(box) > 40 and len(rest) > 30
    names = {q.name for q in box}
    assert {"enclosure_plate", "enclosure_supply", "cover_lower", "cover_upper", "enclosure_rack_back_bar_lower"} <= names
    assert not checks.cross_interferences(box, rest, tolerance=0.05)
    # its plate lies on the far face of the upright, its front further out still
    plate = next(q for q in box if q.name == "enclosure_plate").shape.bounding_box()
    upright = next(q for q in rest if q.name == "upright").shape.bounding_box()
    assert plate.min.X == pytest.approx(upright.max.X, abs=1e-6)
    assert plate.min.Z == pytest.approx(p.cradle.foot_length / 2 + A.MACHINE_GAP)      # clear above the motor's clamp
