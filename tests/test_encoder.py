"""The optional encoder drive (mech/cablemech/encoder.py): the tooth numbers, what goes where along
the sensor's shaft, the printed parts, the extra holes in the side plate, and the error figures.
Tests that need the CAD tools are skipped until `make mech` has installed them."""
import math
import os
import re

import pytest

pytest.importorskip("cad_build", reason="CAD tools not installed (run: make mech)")
pytest.importorskip("build123d", reason="CAD tools not installed (run: make mech)")

from cablemech import assembly as A  # noqa: E402
from cablemech import bom, drawings, verify  # noqa: E402
from cablemech import encoder as N  # noqa: E402
from cablemech import layout as LY  # noqa: E402
from cablemech.params import Params  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="module")
def p():
    return Params().validate()


@pytest.fixture(scope="module")
def P(p):
    return N.plan(p)


def by_name(results):
    return {r.name: r for r in results}


# ---------------------------------------------------------------------------------------------
# tooth numbers
def test_one_turn_of_the_sensor_is_a_whole_number_of_field_turns(p, P):
    """Otherwise the controller would lose the motor's angle each time the sensor passed zero."""
    n, m = p.encoder, p.motor
    assert (n.hub_teeth, n.sensor_teeth, m.pole_pairs) == (115, 20, 23)
    assert P.ratio == 4 and P.ratio * n.hub_teeth == m.pole_pairs * n.sensor_teeth
    assert P.speed_up == pytest.approx(5.75)
    # the firmware works the field's angle out as the sensor's angle times the ratio: after one turn of the
    # motor the sensor has made speed_up turns, and the field pole_pairs turns
    assert P.speed_up * P.ratio == pytest.approx(m.pole_pairs)


def test_tooth_numbers_that_do_not_divide_are_refused():
    for bad in ("encoder.hub_teeth=100", "encoder.hub_teeth=116", "encoder.sensor_teeth=24", "motor.pole_pairs=20"):
        with pytest.raises(ValueError, match="whole number"):
            Params.load(None, [bad])
    # 92 teeth also divides (ratio 5), with the 250 mm belt that suits it
    q = Params.load(None, ["encoder.hub_teeth=92", "encoder.belt_teeth=125"])
    assert N.plan(q).ratio == 5
    assert not [r.line() for r in verify.check_encoder(q) if not r.ok]


def test_centre_distance_fits_the_belt(p, P):
    n = p.encoder
    big, small = N.pitch_diameter(n.hub_teeth) / 2, N.pitch_diameter(n.sensor_teeth) / 2
    assert N.belt_length(P.centre, big, small) == pytest.approx(n.belt_teeth * N.PITCH, abs=1e-6)
    assert P.centre == pytest.approx(65.37, abs=0.01)
    # two pulleys of one size: half the belt less half a pulley's rim
    assert N.belt_length(50.0, 10.0, 10.0) == pytest.approx(2 * 50.0 + 2 * math.pi * 10.0)
    with pytest.raises(ValueError, match="too short"):
        N.centre_distance(Params.load(None, ["encoder.belt_teeth=98"]))
    # enough of the small pulley's teeth are in the belt
    assert N.TEETH_IN_MESH_MIN <= P.wrap_teeth < p.encoder.sensor_teeth / 2


def test_tooth_form(p):
    c = p.encoder.tooth_clearance
    shape = N.groove(c)
    xs, ds = [x for x, _ in shape], [d for _, d in shape]
    assert xs == sorted(xs) and xs[0] == pytest.approx(-xs[-1])               # left to right, symmetrical
    assert max(ds) == pytest.approx(N.TOOTH_HEIGHT + c) and ds[0] == ds[-1] == 0.0
    assert xs[-1] - xs[0] == pytest.approx(1.5 + 2 * c, abs=0.03)             # the belt's tooth is 1.5 mm wide at its root
    # the flanks run into the tip without a step
    steps = [math.dist(a, b) for a, b in zip(shape, shape[1:])]
    assert max(steps) < 0.25
    for teeth in (p.encoder.hub_teeth, p.encoder.sensor_teeth):
        pts = N.rim(teeth, c)
        r = N.pitch_diameter(teeth) / 2 - N.PITCH_LINE
        radii = [math.hypot(x, y) for x, y in pts]
        assert len(pts) == teeth * len(shape)
        assert max(radii) == pytest.approx(r) and min(radii) == pytest.approx(r - N.TOOTH_HEIGHT - c)
        # some of the rim is left between two teeth
        angles = [math.atan2(y, x) for x, y in pts]
        land = r * (angles[len(shape)] - angles[len(shape) - 1])
        assert land > 0.15
    with pytest.raises(ValueError, match="no land"):
        N.rim(20, 0.3)


# ---------------------------------------------------------------------------------------------
# along the sensor's shaft
def test_the_shaft_adds_up(p, P):
    m, n, k = p.motor, p.encoder, p.cradle
    assert P.u_plate_in == m.disc_face_to_locknut and P.u_plate_out == pytest.approx(P.u_plate_in + k.plate_thickness)
    # both pulleys' teeth are in one plane, clear of the side plate
    assert P.hub_thickness == n.flange + n.face
    assert max(P.u_hub_top, P.small_thickness) < P.u_plate_in - 1.5
    # small pulley, spacer, bearing, spacer, bearing, the screw's head: nothing left over
    assert P.small_thickness + P.sleeve == pytest.approx(P.u_bearing_a) == pytest.approx(P.u_plate_out)
    assert P.u_bearing_b == pytest.approx(P.u_bearing_a + N.BEARING[2] + n.bearing_gap)
    assert P.u_head == pytest.approx(P.u_bearing_b + N.BEARING[2])
    assert P.shaft_screw in N.SHAFT_LENGTHS and P.u_shaft_end == pytest.approx(P.u_head - P.shaft_screw)
    assert 0.5 <= P.u_shaft_end and P.shaft_grip >= N.SHAFT_GRIP_MIN          # the screw ends inside the small pulley
    # head, magnet, air, the sensor's package, the board
    assert P.u_magnet == pytest.approx(P.u_head + N.HEAD_HEIGHT + n.magnet_thickness)
    assert P.u_board - n.chip_height - P.u_magnet == pytest.approx(n.air_gap)
    assert P.housing_length == pytest.approx(P.u_board - P.u_plate_out) == pytest.approx(26.5)


def test_nothing_reaches_past_the_disc_face(p):
    """The motor's side cover is somewhere behind that face; only the hub screws go in."""
    L = LY.layout(p)
    for name, shape, _, _ in N.placed(p):
        if "hub_screw" in name:
            continue
        assert shape.bounding_box().max.Y <= L.y_disc + 0.01, name


def test_longer_gap_to_the_side_plate_is_taken_up_by_the_spacer(P):
    q = Params.load(None, ["motor.disc_face_to_locknut=19"])
    Q = N.plan(q)
    assert Q.sleeve == pytest.approx(P.sleeve + 4.0)
    assert Q.shaft_screw == 40.0 and Q.housing_length == pytest.approx(P.housing_length)
    assert not [r.line() for r in verify.check_encoder(q) if not r.ok]


# ---------------------------------------------------------------------------------------------
# parts
def test_parts_are_sound_and_print_without_support(p):
    from cad_build import checks

    for name in A.ENCODER:
        shape = A.part(p, name)
        assert not checks.solid_problems(shape), name
        oh = checks.overhangs(shape)
        assert oh.steep_area <= 5.0 and oh.bridge_span <= 1.0, (name, oh)
        assert shape.bounding_box().min.Z == pytest.approx(0.0, abs=1e-6)
    assert set(A.ENCODER) <= set(A.PRINTED) and all(A.QUANTITY[name] == 1 for name in A.ENCODER)


def test_pulleys_measure_what_they_should(p, P):
    n = p.encoder
    hub, small = N.hub_pulley(p), N.small_pulley(p)
    bb = hub.bounding_box()
    assert (bb.size.X, bb.size.Z) == pytest.approx((P.hub_flange, P.hub_thickness), abs=0.01)
    assert P.hub_outer == pytest.approx(n.hub_teeth * 2 / math.pi - 0.508) == pytest.approx(72.70, abs=0.01)
    bb = small.bounding_box()
    assert (bb.size.X, bb.size.Z) == pytest.approx((P.small_flange, P.small_thickness), abs=0.01)
    assert P.small_outer == pytest.approx(12.22, abs=0.01)
    # the six holes are on the hub's 44 mm circle and leave plastic to the bore and to the teeth
    r = p.motor.disc_bolt_circle / 2
    assert r - n.hub_hole / 2 - P.hub_bore / 2 >= 3.0
    assert P.hub_outer / 2 - N.TOOTH_HEIGHT - n.tooth_clearance - r - N.BUTTON_HEAD[0] / 2 >= 3.0


def test_housing_holds_the_board_over_the_shaft(p, P):
    n = p.encoder
    holes = N.board_holes(p)
    assert sorted(holes) == [(-8.5, -5.5), (-8.5, 5.5), (8.5, -5.5), (8.5, 5.5)]
    # the sensor is in the middle of the four holes, which is over the shaft; the board's length lies
    # along the slots, so it does not cover the two screws that hold the housing
    assert max(abs(x) for x, _ in holes) + N.PAD[0] / 2 <= N.BODY / 2
    assert n.board_width / 2 < n.screw_dx - N.M6_WASHER / 2
    # screws that hold the board have plastic all round
    assert math.hypot(*holes[0]) - N.BOARD_PILOT / 2 - N.CHAMBER / 2 >= 1.2
    bb = N.housing(p).bounding_box()
    assert (bb.size.X, bb.size.Y, bb.size.Z) == pytest.approx((2 * (n.screw_dx + 8.0), N.BODY, P.housing_length), abs=0.01)


def test_side_plate_gets_three_holes(p, P):
    from cad_build import checks

    L, k, n = LY.layout(p), p.cradle, p.encoder
    holes = N.plate_holes(p)
    assert [(x, d) for x, _, d, _ in holes] == [(-n.screw_dx, N.M6_TAP), (0.0, N.PLATE_HOLE), (n.screw_dx, N.M6_TAP)]
    assert {z for _, z, _, _ in holes} == {P.z_shaft} and P.z_shaft == pytest.approx(L.axle_height - P.centre)
    plain, drilled = A.part(p, "side_plate"), N.side_plate(p)
    lost = sum(math.pi * d * d / 4 * k.plate_thickness for _, _, d, _ in holes)
    assert plain.volume - drilled.volume == pytest.approx(lost, rel=1e-3)
    assert not checks.solid_problems(drilled)
    # only the plate away from the drum is changed
    group = {q.name: q for q in A.with_encoder(A.cradle_group(p), p)}
    assert group["side_plate_other"].shape.volume == pytest.approx(drilled.volume)
    assert group["side_plate_drum"].shape.volume == pytest.approx(plain.volume)


def test_drawing_of_the_drilled_side_plate(p, tmp_path):
    drawings.write(p, tmp_path)
    got = drawings.read_back(tmp_path / "side_plate_encoder.dxf")
    assert got["kinds"]["CIRCLE"] == 6 and got["units"] == 4
    assert got["size"] == pytest.approx((p.cradle.plate_width, LY.layout(p).plate_height), abs=0.01)


# ---------------------------------------------------------------------------------------------
# checks
def test_checks_pass_as_shipped(p):
    results = verify.check_encoder(p)
    assert len(results) == 7 and not [r.line() for r in results if not r.ok]


def test_checks_catch_a_hub_with_too_little_room():
    q = Params.load(None, ["motor.disc_face_to_locknut=12"])
    got = by_name(verify.check_encoder(q))
    assert not got["encoder: room beside the hub"].ok
    with pytest.raises(ValueError, match="no standard M5 screw"):
        N.plan(Params.load(None, ["motor.disc_thread_depth=5.2"]))


def test_checks_catch_a_housing_that_would_sit_on_the_foot():
    # a longer belt puts the sensor's shaft lower, down where the foot's upright leg is
    q = Params.load(None, ["encoder.belt_teeth=150"])
    got = by_name(verify.check_encoder(q))
    assert not got["encoder: holes in the side plate"].ok


def test_angle_error_figures(p, P):
    e = N.angle_error(p)
    assert e.hall_step == pytest.approx(1.89, abs=0.01)                       # mm of cord between Hall edges
    assert e.sensor == pytest.approx(P.ratio * N.SENSOR_INL) == pytest.approx(3.2)
    assert e.direct == pytest.approx(p.motor.pole_pairs * N.SENSOR_INL) == pytest.approx(18.4)
    # 0.1 mm of run-out is 0.1 / pitch radius at the motor, times the pole pairs
    assert e.per_runout == pytest.approx(math.degrees(0.1 / (P.hub_pitch / 2)) * 23) == pytest.approx(3.6, abs=0.01)
    assert e.sensor < e.trued < e.as_built < e.hall
    assert e.loss(e.hall) == pytest.approx(0.134, abs=0.001)
    assert e.loss(e.trued) < 0.01 and e.loss(e.as_built) < 0.03
    assert by_name(verify.check_encoder(p))["encoder: angle error"].ok


def test_parts_list(p, P):
    items = {item: qty for item, qty, _ in bom.hardware_encoder(p)}
    assert any("140 teeth (280 mm)" in item for item in items)
    assert items[f"M5 x {P.hub_screw:g} button head screw (ISO 7380)"] == 6
    assert any(f"M5 x {P.shaft_screw:g} hexagon head screw" in item and "stainless" in item for item in items)
    assert items["Ball bearing 625ZZ (5 x 16 x 5 mm)"] == 2
    assert all("](https://" in N.where_to_buy(item) for item in items)         # each has a shop, and each shop an item
    assert len({N.where_to_buy(item) for item in items}) == len(N.SHOPS) == len(items)
    readme = open(os.path.join(ROOT, "mech", "README.md")).read()
    for _, shop in N.SHOPS:
        assert re.search(r"\((https://[^)]+)\)", shop).group(1) in readme
    other = Params.load(None, ["encoder.hub_teeth=92", "encoder.belt_teeth=125"])
    assert [N.where_to_buy(item) for item, _, _ in N.hardware(other) if item.startswith("Closed")] == [""]      # no link to the wrong belt
    facts = " ".join(N.facts(p))
    assert "encoder ratio to 4" in facts and "5.75 times" in facts


# ---------------------------------------------------------------------------------------------
@pytest.mark.slow
def test_nothing_overlaps(p):
    for r in verify.check_encoder_interference(p):
        assert r.ok, r.line()


@pytest.mark.slow
def test_overlap_check_notices_a_small_pulley_against_the_plate(p):
    """Sanity of the check: with less room beside the hub the small pulley runs into the side plate."""
    q = Params.load(None, ["motor.disc_face_to_locknut=10.5"])
    assert not verify.check_encoder_interference(q)[0].ok
