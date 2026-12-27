"""The drum and the motor mounts (mech/cablemech): the axle budget, the load figures, the parts and the
drawings.  Tests that need the CAD tools are skipped until `make mech` has installed them."""
import math
import os
import re

import pytest

pytest.importorskip("cad_build", reason="CAD tools not installed (run: make mech)")

from cablemech import layout as LY  # noqa: E402
from cablemech import loads  # noqa: E402
from cablemech.params import Params, load  # noqa: E402


@pytest.fixture(scope="module")
def p():
    return Params().validate()


@pytest.fixture(scope="module")
def L(p):
    return LY.layout(p)


# ---------------------------------------------------------------------------------------------
# parameters
def test_params_file_matches_the_defaults(root, p):
    """params.toml is documentation as much as input: a typo in it must not change the design."""
    assert load(os.path.join(root, "mech", "params.toml")) == p


def test_bad_values_are_refused():
    for bad in ("drum.bore=40", "drum.pitch=3.0", "cord.dead_wraps=1", "rack.tube_width=120", "motor.axle_flats=14"):
        with pytest.raises(ValueError):
            Params.load(None, [bad])
    with pytest.raises(KeyError):
        Params.load(None, ["drum.nonsense=1"])


def test_drum_agrees_with_firmware_and_readme(root, L, p):
    """The script turns force into current with drum-r; the drum must be the one it assumes."""
    lisp = open(os.path.join(root, "firmware", "lisp", "cable.lisp")).read()
    drum_r = float(re.search(r"\(def drum-r ([0-9.]+)\)", lisp).group(1))
    x_max = float(re.search(r"\(def x-max ([0-9.]+)\)", lisp).group(1))
    f_max = float(re.search(r"\(def f-max ([0-9.]+)\)", lisp).group(1))
    assert drum_r * 1000 == pytest.approx(L.pitch_radius, abs=0.05)
    assert x_max * 1000 <= p.cord.travel + 1e-6, "the script lets out more cord than the drum keeps dead wraps for"
    assert f_max == pytest.approx(p.cord.force_max)
    readme = open(os.path.join(root, "README.md")).read()
    assert "%g mm-pitch" % p.drum.pitch in readme and "%.0f mm at the bottom" % p.drum.root_diameter in readme


# ---------------------------------------------------------------------------------------------
# does it fit on the axle
def test_default_drum_fits_the_axle(p, L):
    k = p.cradle
    assert L.wraps == pytest.approx(p.cord.dead_wraps + p.cord.travel / (2 * math.pi * L.pitch_radius))
    assert L.drum_length == pytest.approx(L.wraps * p.drum.pitch + p.cord.diameter + 2 * LY.GROOVE_END_GAP + 2 * p.drum.flange_thickness)
    assert L.spacer == pytest.approx(L.spacer_washers * k.axle_washer)
    assert L.gap_plate >= p.drum.gap_plate
    assert L.gap_plate < p.drum.gap_plate + k.axle_washer          # no more washers than needed
    assert L.nut_engagement_drum >= k.nut_engagement_min
    assert L.nut_engagement_other >= k.nut_engagement_min
    # the stack adds up to the axle
    stack = p.drum.gap_motor + L.drum_length + L.gap_plate + k.plate_thickness + k.axle_washer
    assert stack == pytest.approx(p.motor.seat_to_locknut + L.spacer + k.plate_thickness + k.axle_washer)
    assert stack + L.nut_engagement_drum <= LY.room(p) + 1e-9


def test_longest_travel_is_the_limit(p):
    """A drum for the longest travel still fits; one wrap more does not."""
    k = p.cradle
    longest = LY.longest_travel(p)
    assert longest >= p.cord.travel
    fits = Params.load(None, [f"cord.travel={longest - 1:.3f}"])
    assert LY.layout(fits).nut_engagement_drum >= k.nut_engagement_min - 1e-6
    over = Params.load(None, [f"cord.travel={longest + 262:.3f}"])
    assert LY.layout(over).nut_engagement_drum < k.nut_engagement_min


def test_shorter_axle_means_less_travel(p):
    travels = [LY.longest_travel(p, float(r)) for r in (55, 60, 65, 70, 75)]
    assert travels == sorted(travels) and travels[0] < 1300 < 2500 < travels[-1]
    # a third dead wrap costs one turn of travel
    assert LY.longest_travel(p) - LY.longest_travel(p, dead_wraps=3.0) == pytest.approx(2 * math.pi * 41.5, rel=1e-6)


def test_disc_side_has_no_room(p):
    """Why the drum goes on the freewheel side: the disc mount is only about 15 mm inside the frame."""
    disc = Params.load(None, ["motor.seat_to_locknut=15.25"])
    assert LY.longest_travel(disc) < 0.55 * LY.longest_travel(p)


def test_drum_screws_are_a_stock_length(p, L):
    assert L.bolt_length in LY.M5_LENGTHS
    assert LY.M5_HEAD_HEIGHT + 0.5 <= L.cbore_depth <= 10.5
    assert L.drum_length - L.recess_depth - L.cbore_depth + L.bolt_engagement == pytest.approx(L.bolt_length)
    assert L.bolt_engagement <= p.adapter.thickness - 1.0
    # wall left between a counterbore and the bore
    assert p.adapter.bolt_circle / 2 - LY.M5_CBORE / 2 - p.drum.bore / 2 >= 1.2


# ---------------------------------------------------------------------------------------------
# loads
def test_loads_by_hand(p, L):
    f = loads.loads(p, L)
    assert f.torque == pytest.approx(1112.0 * 0.0415, rel=1e-6)                     # 46 N m
    assert f.plate_force_drum + f.plate_force_other == pytest.approx(1112.0)
    assert 0.75 < f.plate_force_drum / 1112.0 < 0.9                                 # the drum is next to its plate
    assert f.drum_pressure == pytest.approx(1112.0 / (40.0 * p.drum.pitch))
    assert f.drum_stress_barrel == pytest.approx(2 * f.drum_pressure * 1600 / (1600 - 256))
    assert f.anchor_force == pytest.approx(1112.0 * math.exp(-0.06 * 4 * math.pi))  # two dead wraps
    assert f.drum_bolt_shear == pytest.approx(f.torque / (6 * 0.022) + 1112.0 / 6)
    assert loads.preload(50.0, 14.0) == pytest.approx(17857, rel=1e-3)


def test_slot_force_matches_published_figure(p, L):
    """Grin Technologies quote just under 1000 lbf of spreading force on each dropout for 40 N m on a
    12 mm axle; the same sum for this axle and torque should land in that region."""
    f = loads.loads(p, L)
    per_plate_lbf = f.flat_force / 2 / loads.LBF
    assert 700 < per_plate_lbf < 1100


def test_every_load_is_inside_its_limit(p, L):
    low = [g for g in loads.margins(p, L) if g.factor < 1.15]
    assert not low, [(g.what, round(g.factor, 2)) for g in low]


def test_drum_material_limits(p, L):
    alu = loads.drum_force_limit(p, "6061-T6 aluminium, machined", L)
    nylon = loads.drum_force_limit(p, "PA12 nylon, MJF or SLS print", L)
    petg = loads.drum_force_limit(p, "PETG, filament print, solid", L)
    assert alu > 3 * p.cord.force_max
    assert petg < nylon < p.cord.force_max, "the README says printed drums are for reduced force"


def test_flatted_axle_section():
    # no flats: a round bar; flats cost about a tenth of a 13 mm bar's stiffness the weak way
    assert loads.flatted_modulus(13.0, 12.999) == pytest.approx(math.pi * 13.0**3 / 32, rel=0.01)
    assert 0.6 < loads.flatted_modulus(13.08, 10.0) / (math.pi * 13.08**3 / 32) < 0.9


def test_other_racks(p):
    """2 x 3 and 2 x 2 inch uprights: the clamp bolts stay clear of the plates and come in stock lengths."""
    for width, depth in ((76.2, 76.2), (50.8, 76.2), (76.2, 50.8), (50.8, 50.8)):
        q = Params.load(None, [f"rack.tube_width={width}", f"rack.tube_depth={depth}"])
        M = LY.layout(q)
        assert M.clamp_y1 - M.clamp_y0 == pytest.approx(width + 2 * q.rack.bolt_gap + q.cradle.base_bolt)
        assert M.clamp_bolt_length % 10 == 0 and M.clamp_bolt_length >= depth + 2 * q.cradle.plate_thickness + 2 * q.rack.pad_thickness + 12
        assert M.rail_y0 < M.clamp_y0 - 15 and M.clamp_y1 + 15 < M.rail_y1
        assert loads.loads(q, M).clamp_slip_force > 5 * q.cord.force_max


# ---------------------------------------------------------------------------------------------
# geometry (needs build123d)
@pytest.fixture(scope="module")
def cad():
    pytest.importorskip("build123d", reason="CAD tools not installed (run: make mech)")
    from cablemech import assembly, cradle, drawings, drum, jigs, rack, verify

    class Cad:
        pass

    c = Cad()
    c.assembly, c.cradle, c.drawings, c.drum, c.jigs, c.rack, c.verify = assembly, cradle, drawings, drum, jigs, rack, verify
    return c


def test_drum_solid(cad, p, L):
    from cad_build import checks

    d = cad.drum.drum(p)
    assert not checks.solid_problems(d)
    bb = d.bounding_box()
    assert (bb.size.X, bb.size.Y, bb.size.Z) == pytest.approx((p.drum.flange_diameter, p.drum.flange_diameter, L.drum_length), abs=0.01)
    # the groove took out about its cross-section times its length
    r, depth = p.drum.groove_radius, p.drum.groove_depth
    half = math.acos((r - depth) / r)
    segment = r * r * (half - math.sin(2 * half) / 2)
    groove = segment * L.wraps * 2 * math.pi * (L.root_radius + depth / 2)
    solid_of_revolution = math.pi * (
        (50.0**2 - 16.0**2) * 2 * p.drum.flange_thickness + (L.crest_radius**2 - 16.0**2) * (L.drum_length - 2 * p.drum.flange_thickness)
    )
    recess = math.pi * ((30.0**2 - 16.0**2) * L.recess_depth + ((L.relief_diameter / 2) ** 2 - 16.0**2) * L.relief_depth)
    holes = 6 * math.pi * (2.65**2 * (L.drum_length - L.recess_depth - L.cbore_depth) + 4.5**2 * L.cbore_depth)
    expect = solid_of_revolution - recess - holes - groove
    assert d.volume == pytest.approx(expect, rel=0.02)
    assert 400 < cad.drum.mass(p) < 600          # grams, aluminium


def test_cord_leaves_the_bottom_and_tightens_the_adapter(cad, p, L):
    """Placed on the axle, the wound cord's free end is at the bottom of the drum and runs off towards +x;
    pulled, it turns the drum clockwise seen from the drum side: the way a right-hand thread tightens."""
    from build123d import Rot

    from cablemech import standins

    _, start, tangent = cad.drum.cord_on_drum(p)
    turn = Rot(0, 0, cad.assembly.drum_turn(p))
    from build123d import Vertex

    placed = standins.on_axle(turn * Vertex(start.X, start.Y, start.Z), L.y_drum0, L.axle_height)
    c = placed.center()
    assert (c.X, c.Z) == pytest.approx((0.0, L.axle_height - L.pitch_radius), abs=1e-6)
    assert c.Y == pytest.approx(L.y_cord_last, abs=1e-6)
    # direction of the helix at the free end, towards the anchor, after the same placement
    ahead = standins.on_axle(turn * Vertex(start.X + tangent.X, start.Y + tangent.Y, start.Z + tangent.Z), L.y_drum0, L.axle_height).center()
    assert ahead.X - c.X < -0.99, "the cord on the drum runs back towards -x, so the free end leaves towards +x"
    assert ahead.Y - c.Y > 0, "the wraps progress towards the anchor at the outer end"
    # torque of a pull towards +x at the bottom, about +y (out of the drum's outer end): negative = clockwise seen from there
    torque_y = (c.Z - L.axle_height) * 1.0 - 0.0
    assert torque_y < 0


def test_parts_are_single_solids(cad, p):
    from cad_build import checks

    for name in cad.assembly.QUANTITY:
        assert not checks.solid_problems(cad.assembly.part(p, name)), name


def test_plate_slot_fits_the_axle(cad, p, L):
    """The axle with its flats drops into the slot and rests on the end hole without overlapping the plate."""
    from cad_build import checks

    from cablemech import standins

    plate = cad.assembly.cradle_group(p)[0]
    assert plate.name == "side_plate_drum"
    axle = standins.axle(p, L)
    assert checks.overlap_volume(plate.shape, axle) < 0.05
    assert L.slot_width - p.motor.axle_flats == pytest.approx(p.cradle.slot_clearance)
    assert L.axle_height - L.slot_hole_z == pytest.approx(3.894, abs=0.01)


def test_drawings(cad, p, L, tmp_path):
    made = cad.drawings.write(p, tmp_path)
    assert {m.name for m in made} == {f"{n}.{e}" for n in ("side_plate", "side_plate_encoder", "rack_rail", "rack_back_bar") for e in ("dxf", "svg")}
    plate = cad.drawings.read_back(tmp_path / "side_plate.dxf")
    assert plate["units"] == 4                                      # millimetres
    assert plate["size"] == pytest.approx((p.cradle.plate_width, L.plate_height), abs=0.01)
    assert plate["kinds"] == {"LINE": 11, "ARC": 1, "CIRCLE": 3}    # outline with slot, two bolt holes and the keeper
    rail = cad.drawings.read_back(tmp_path / "rack_rail.dxf")
    assert rail["size"] == pytest.approx((p.cradle.plate_width, L.rail_length), abs=0.01) and rail["kinds"]["CIRCLE"] == 4
    for r in cad.verify.check_drawings(p, tmp_path):
        assert r.ok, r.line()


def test_jigs_mark_where_the_holes_are(cad, p, L):
    """Each guide hole of the plate jig is over a hole (or the slot's end) of the plate it marks."""
    k = p.cradle
    w, h = k.plate_width, L.plate_height
    def guide_holes(part):
        """(x, y) of the middle of every guide hole, from the circles where they meet the part's faces."""
        found = set()
        for e in part.edges():
            if e.geom_type.name == "CIRCLE" and abs(e.radius - cad.jigs.GUIDE / 2) < 1e-6:
                found.add((round(e.arc_center.X, 2), round(e.arc_center.Y, 2)))
        return sorted(found)

    guides = guide_holes(cad.jigs.jig_plate(p))
    expect = sorted([
        (round(w / 2 - k.joint_spacing / 2, 2), round(h - k.joint_height, 2)), (round(w / 2 + k.joint_spacing / 2, 2), round(h - k.joint_height, 2)),
        (round(w / 2, 2), round(h - L.slot_hole_z, 2)), (round(w / 2 + L.keeper_x, 2), round(h - L.keeper_z, 2)),
    ])
    # and the row of three for the optional encoder drive
    from cablemech import encoder

    extra = sorted((round(w / 2 + x, 2), round(h - z, 2)) for x, z, _, _ in encoder.plate_holes(p))
    assert len(extra) == 3 and not set(extra) & set(expect)
    assert guides == sorted(expect + extra)
    # the foot jig works from both ends: its two holes are mirror images about its middle
    foot = cad.jigs.jig_foot(p)
    ys = [y for _, y in guide_holes(foot)]
    assert {x for x, _ in guide_holes(foot)} == {k.base_bolt_offset}
    n = foot.bounding_box().size.Y
    assert ys == pytest.approx([k.foot_length / 2 - k.base_bolt_x_outer, k.foot_length / 2 - L.base_x_inner])
    assert ys[0] + ys[1] == pytest.approx(n)
    # and it ends where the edge of the side plate goes
    assert n == pytest.approx(k.foot_length / 2 - k.plate_width / 2)
    holes = sorted(k.foot_length / 2 + x for x in cad.cradle.base_bolt_xs(p))
    assert holes[:2] == pytest.approx(ys) and holes[2:] == pytest.approx([k.foot_length - y for y in reversed(ys)])


def test_checks_catch_a_drum_that_is_too_long(cad):
    q = Params.load(None, ["cord.travel=2600"])
    results = {r.name: r for r in cad.verify.check_fit(q)}
    assert not results["axle length, drum side"].ok
    assert results["axle length, other side"].ok


def test_checks_catch_an_overlap(cad, p):
    """Sanity of the overlap check itself: a drum with no gap to the plate collides with it."""
    from cad_build import checks

    from cablemech.assembly import Placed

    parts = {q.name: q for q in cad.assembly.floor_group(p)}
    from build123d import Pos

    shoved = Placed("drum", Pos(0, 6, 0) * parts["drum"].shape, "drum")
    hits = checks.interferences([shoved, parts["side_plate_drum"]], tolerance=0.05)
    assert hits and hits[0][2] > 100


@pytest.mark.slow
def test_design_checks_pass(cad, p):
    failed = [r.line() for r in cad.verify.run(p) if not r.ok]
    assert not failed, failed


@pytest.mark.slow
def test_build_writes_everything(cad, root, tmp_path):
    from cablemech import build

    out = tmp_path / "out"
    status = build.main(["--params", os.path.join(root, "mech", "params.toml"), "--out", str(out), "--no-previews"])
    assert status == 0
    for name in ("drum.step", "drum.stl", "steel/side_plate.dxf", "steel/side_plate.step", "steel/foot.step", "steel/rack_rail.dxf",
                 "steel/rack_back_bar.dxf", "print/jig_plate.stl", "print/jigs.3mf", "print/rack_pads.3mf", "assembly_floor.step",
                 "assembly_rack.step", "report.md",
                 "aluminium/enclosure_plate.dxf", "aluminium/enclosure_plate.svg", "aluminium/enclosure_plate.step", "aluminium/controller_bar.dxf",
                 "print/cover_lower.stl", "print/cover_upper.stl", "print/board_tray.stl", "print/joint_block.stl", "print/wall_spacer.stl",
                 "print/cover_lower.3mf", "print/cover_upper.3mf", "print/enclosure_parts.3mf", "assembly_enclosure.step",
                 "steel/side_plate_encoder.dxf", "print/encoder_hub_pulley.stl", "print/encoder_small_pulley.stl", "print/encoder_housing.stl",
                 "print/encoder.3mf", "assembly_encoder.step"):
        assert (out / name).stat().st_size > 500, name
    report = (out / "report.md").read_text()
    assert "FAIL" not in report and "passed" in report
    assert "## Electronics enclosure" in report and "### Holes in the plate" in report and "| cover | 8 | M4 tapped |" in report
    assert "## Encoder drive (optional)" in report and "set the controller's encoder ratio to 4" in report
