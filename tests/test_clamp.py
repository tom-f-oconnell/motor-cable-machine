"""The stand-alone regeneration clamp (hw/cmdrive/clamp.py): both variants are the same circuit,
switch at safe voltages, can feed their own 12 V rail, and are wired the right way round."""
import io
import os
import subprocess

import pytest

from cmdrive import clamp, jlc, schematic, verify
from cmdrive import circuit as circuit_mod
from cmdrive.netlist import NC

VARIANTS = list(clamp.VARIANTS)


@pytest.fixture(scope="module", params=VARIANTS)
def c(request):
    return clamp.build(request.param)


def variant(c):
    return c.name.rsplit("_", 1)[1]


def between(c, a, b, prefix=""):
    return [p for p in c.parts.values()
            if len(p.conn) == 2 and set(p.conn.values()) == {a, b} and p.ref.startswith(prefix)]


def test_model_checks_are_clean(c):
    assert c.check() == []
    for p in c.parts.values():
        assert set(p.conn) == set(p.type.pins), p.ref


@pytest.mark.parametrize("v", VARIANTS)
def test_chopper_switches_above_the_supply_and_below_every_rating(v):
    v_on, v_off = clamp.thresholds(v)
    psu_max = 52.8                       # top of the LRS-600N2-48 adjustment range
    assert psu_max + 2.0 < v_off < v_on < clamp.TVS_STANDOFF
    assert 1.5 < v_on - v_off < 4.0
    # 17.5 A in the resistor: inside the FET, the diode's surge rating and 12 AWG wire
    assert v_on / clamp.BRAKE_OHMS < 20


def test_thresholds_match_the_cmdrive_chopper_they_were_taken_from():
    on, _ = circuit_mod.brake_thresholds()
    for v in VARIANTS:
        assert clamp.thresholds(v)[0] == pytest.approx(on, abs=0.05)


@pytest.mark.parametrize("v", VARIANTS)
def test_the_12v_rail_can_feed_everything_on_it(v):
    assert 11.0 < clamp.rail_volts(v) < 13.0            # inside the gate driver's and the FET's ratings
    for bus, braking in ((clamp.BUS_MIN, False), (48.0, False), (clamp.thresholds(v)[1], True)):
        have, need = clamp.rail_budget(v, bus, braking)
        assert have > need, "%s at %g V: %.1f mA available, %.1f mA needed" % (v, bus, have * 1e3, need * 1e3)
    # and the regulator is not asked to burn much when the load is light
    have, _ = clamp.rail_budget(v, clamp.TVS_STANDOFF)
    assert have * clamp.rail_volts(v) < 0.25


def test_dropper_resistors_are_inside_their_ratings():
    # smd: eight 0603 (0.1 W each) share the heat; tht: one 2 W part
    assert clamp.dropper_watts("smd") / 8 < 0.07
    assert clamp.dropper_watts("tht") < 0.4 * 2


def test_input_diode_blocks_current_back_into_the_supply(c):
    if variant(c) == "smd":
        # N-channel FET: body diode conducts source -> drain, so the source faces the supply
        assert c.net_of("Q1", "S") == "VIN" and c.net_of("Q1", "D") == "VBUS"
        assert c.net_of("U1", "IN") == "VIN" and c.net_of("U1", "OUT") == "VBUS"
        assert c.net_of("U1", "GATE") == c.net_of("Q1", "G")
        assert c.net_of("U1", "GND") == "IDGND"
        assert c.net_of("D1", "K") == "VIN" and c.net_of("D1", "A") == "IDGND"
        assert c.net_of("D2", "A") == "IDGND" and c.net_of("D2", "K") == "GND"
    else:
        br = c.parts["BR1"]
        assert c.net_of("BR1", "AC1") == "VIN" and c.net_of("BR1", "AC2") == "VIN"
        assert c.net_of("BR1", "+") == "VBUS"
        assert [n for n in br.conn.values() if n == NC] and "GND" not in br.conn.values()


def test_brake_chopper_polarity(c):
    # rising bus -> divider above the reference -> open-collector output released -> driver on -> FET on
    assert c.net_of("U2", "INA+") == "BRK_DIV" and c.net_of("U2", "INA-") == "VREF_F"
    assert between(c, "BRK_CMP", "BRK_DIV", "R"), "hysteresis resistor missing"
    assert between(c, "+12V", "BRK_CMP", "R"), "comparator pull-up missing"
    drv_in = c.net_of("U3", "IN+" if variant(c) == "smd" else "INPUT")
    assert drv_in == ("BRK_CMD" if variant(c) == "smd" else "BRK_CMP")
    assert between(c, drv_in, "GND", "R"), "a floating driver input must be held off"
    assert c.net_of("Q2", "S") == "GND" and c.net_of("Q2", "D") == "BRK_SW"
    assert between(c, "BRK_G", "GND", "R"), "gate pull-down missing"
    # the diode across the resistor conducts from the switch node up to the bus
    assert c.net_of("D4", "A") == "BRK_SW" and c.net_of("D4", "K") == "VBUS"
    assert c.net_of("D3", "K") == "VBUS" and c.net_of("D3", "A") == "GND"
    # the resistor goes between R+ (the bus) and R- (the switch)
    assert c.net_of("J5", "Pin_1") == "VBUS" and c.net_of("J6", "Pin_1") == "BRK_SW"


def test_nothing_but_the_threshold_network_loads_the_comparator_output(c):
    """thresholds() assumes pull-up, pull-down and hysteresis resistor only.  An LED on this node
    would pull it down and narrow the hysteresis."""
    nets = {"BRK_CMP", "BRK_CMD"} & set(c.nets())
    for p in c.parts.values():
        if set(p.conn.values()) & nets and p.type.prefix == "D":
            pytest.fail("%s is on the comparator output" % p.ref)
    assert c.net_of("D5", "A") == "BRK_LED" and between(c, "BRK_DRV", "BRK_LED", "R")


def test_both_references_are_wired_as_shunt_regulators(c):
    assert c.net_of("U4", "R") == c.net_of("U4", "K") == "VREF_2V5" and c.net_of("U4", "A") == "GND"
    assert c.net_of("U5", "K") == "+12V" and c.net_of("U5", "A") == "GND" and c.net_of("U5", "R") == "REG_FB"
    assert between(c, "REG_FB", "GND", "R")


def test_smd_variant_uses_only_parts_already_in_the_cmdrive_catalogue():
    known = {t.lcsc for t in circuit_mod.build().bom()}
    for ptype, refs in clamp.build("smd").bom().items():
        assert ptype.lcsc in known, "%s (%s) is not a cmdrive part" % (ptype.key, refs)
        assert ptype.jlc in ("basic", "pref", "ext", "hand")


def test_perfboard_variant_is_all_hand_soldered_and_its_key_parts_can_be_looked_up():
    c = clamp.build("tht")
    assert {t.jlc for t in c.bom()} == {"hand"}
    numbered = {t.mpn for t in c.bom() if t.lcsc}
    assert {"IRFB4110PBF", "LM393P", "TL431ACLPR", "TC4420CPA", "KBPC5010", "1.5KE68A", "SB5100"} <= numbered


def test_wiring_list_names_every_net_and_part():
    c = clamp.build("tht")
    text = clamp.wiring_list(c)
    for net in c.nets():
        assert "| %s |" % net in text
    for ref in c.parts:
        assert ref in text


# ------------------------------------------------------------------ stock check
LCSC_REPLY = {"productCode": "C2650", "productModel": "IRFB4110PBF", "brandNameEn": "Infineon",
              "encapStandard": "TO-220", "stockNumber": 14435,
              "productPriceList": [{"ladder": 1, "productPrice": "1.0096", "usdPrice": 1.0096},
                                   {"ladder": 10, "productPrice": "0.8939", "usdPrice": 0.8939}]}


def test_lcsc_reply_is_read_like_a_jlcpcb_record():
    rec = jlc.lcsc_record(LCSC_REPLY, "C2650")
    assert rec["stockCount"] == 14435 and rec["componentModelEn"] == "IRFB4110PBF"
    assert jlc.unit_price(rec, 1) == pytest.approx(1.0096) and jlc.unit_price(rec, 25) == pytest.approx(0.8939)
    assert jlc.lcsc_record(LCSC_REPLY, "C9999") is None and jlc.lcsc_record(None, "C2650") is None


def test_stock_check_of_the_perfboard_parts_reports_shortages(monkeypatch):
    c = clamp.build("tht")
    by_code = {t.lcsc: t for t in c.bom() if t.lcsc}

    def fake(code, retries=3):
        t = by_code[code]
        reply = dict(LCSC_REPLY, productCode=code, productModel=t.mpn, stockNumber=1 if t.mpn == "1.5KE68A" else 5000)
        return jlc.lcsc_record(reply, code)

    monkeypatch.setattr(jlc, "lookup_lcsc", fake)
    monkeypatch.setattr(jlc.time, "sleep", lambda s: None)
    out = io.StringIO()
    rows, problems = jlc.check(c, boards=2, out=out, source="lcsc")
    assert len(rows) == len(by_code)
    assert len(problems) == 1 and "1.5KE68A" in problems[0] and "LCSC has 1" in problems[0]


# -------------------------------------------------------------------- KiCad
@pytest.mark.slow
@pytest.mark.parametrize("v", VARIANTS)
def test_kicad_reads_back_the_same_netlist(v, kicad_env, tmp_path):
    c = clamp.build(v)
    root_sheet = schematic.write(c, str(tmp_path))
    net = os.path.join(str(tmp_path), "netlist.net")
    subprocess.run([kicad_env["KICAD_CLI"], "sch", "export", "netlist", "--output", net, root_sheet],
                   env=kicad_env, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert verify.compare_netlist(c, net) == []
