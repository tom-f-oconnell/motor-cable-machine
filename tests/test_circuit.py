"""The circuit model: the checks that stand in for an electrical rule check, and the wiring of the
blocks whose polarity or order matters."""
import pytest

from cmdrive import circuit as circuit_mod
from cmdrive.netlist import NC

PHASES = "ABC"


def parts_between(c, net_a, net_b, prefix=""):
    """Two-pin parts connected between two nets."""
    out = []
    for p in c.parts.values():
        nets = [n for n in p.conn.values()]
        if len(nets) == 2 and set(nets) == {net_a, net_b} and p.ref.startswith(prefix):
            out.append(p)
    return out


def test_model_checks_are_clean(circuit):
    assert circuit.check() == []


def test_every_assembled_part_has_a_jlcpcb_number(circuit):
    for ptype, refs in circuit.bom().items():
        if ptype.jlc in ("basic", "pref", "ext"):
            assert ptype.lcsc and ptype.lcsc.startswith("C"), "%s (%s) has no JLCPCB part number" % (
                ptype.key, refs)
    kinds = {p.type.jlc for p in circuit.parts.values()}
    assert kinds <= {"basic", "pref", "ext", "hand", "none"}


def test_hand_soldered_parts_are_few(circuit):
    hand = [p.ref for p in circuit.parts.values() if p.type.jlc == "hand" and not p.dnp]
    assert set(hand) >= {"CB1", "CB2", "CB3"}
    assert len(hand) <= 6


# ---------------------------------------------------------------- power path
def test_ideal_diode_blocks_current_back_into_the_supply(circuit):
    c = circuit
    # N-channel FET: body diode conducts source -> drain, so the source faces the supply
    assert c.net_of("Q8", "S") == "VIN" and c.net_of("Q8", "D") == "VBUS"
    assert c.net_of("U10", "IN") == "VIN" and c.net_of("U10", "OUT") == "VBUS"
    assert c.net_of("U10", "GATE") == c.net_of("Q8", "G")
    # the controller's ground hangs on two diodes so that reversed leads cannot bias it
    assert c.net_of("U10", "GND") == "IDGND" != "GND"
    assert c.net_of("D101", "K") == "VIN" and c.net_of("D101", "A") == "IDGND"
    assert c.net_of("D102", "A") == "IDGND" and c.net_of("D102", "K") == "GND"


def test_brake_chopper_switches_on_above_the_supply_and_below_every_rating():
    v_on, v_off = circuit_mod.brake_thresholds()
    psu_max = 52.8            # top of the LRS-600N2-48 adjustment range
    tvs_standoff = 58.0       # SMDJ58A
    assert psu_max + 2.0 < v_off < v_on < tvs_standoff
    assert 1.5 < v_on - v_off < 4.0


def test_brake_chopper_polarity(circuit):
    c = circuit
    # rising bus -> divider above the reference -> open-collector output released -> driver on -> FET on
    assert c.net_of("U11", "INA+") == "BRK_DIV" and c.net_of("U11", "INA-") == "VREF_F"
    assert c.net_of("U12", "IN+") == "BRK_CMD" and c.net_of("U12", "IN-") == "GND"
    assert parts_between(c, "BRK_CMP", "BRK_DIV"), "hysteresis resistor missing"
    assert parts_between(c, "+12V", "BRK_CMP"), "comparator pull-up missing"
    assert c.net_of("Q7", "S") == "GND" and c.net_of("Q7", "D") == "BRK_SW"
    # the diode across the resistor conducts from the switch node up to the bus
    assert c.net_of("D104", "A") == "BRK_SW" and c.net_of("D104", "K") == "VBUS"
    # with no firmware at all, a floating command is held off
    assert parts_between(c, "BRK_CMD", "GND", "R")


# -------------------------------------------------------------------- bridge
@pytest.mark.parametrize("i,x", list(enumerate(PHASES)))
def test_half_bridge_wiring(circuit, i, x):
    c = circuit
    hs, ls, shunt = "Q%d" % (2 * i + 1), "Q%d" % (2 * i + 2), "RS%d" % (i + 1)
    assert c.net_of(hs, "D") == "VBUS" and c.net_of(hs, "S") == "PH_" + x
    assert c.net_of(ls, "D") == "PH_" + x and c.net_of(ls, "S") == "LS_" + x
    assert set(c.parts[shunt].conn.values()) == {"LS_" + x, "GND"}
    # driver outputs reach the gates through their resistors; the switch-node pin sees the phase
    assert c.net_of("U2", "SH" + x) == "PH_" + x
    assert parts_between(c, c.net_of("U2", "GH" + x), c.net_of(hs, "G"), "R")
    assert parts_between(c, c.net_of("U2", "GL" + x), c.net_of(ls, "G"), "R")
    # the amplifier inputs are Kelvin taps on the shunt, not the power nets themselves
    sp, sn = c.net_of("U2", "SP" + x), c.net_of("U2", "SN" + x)
    assert sp not in ("LS_" + x, "GND") and sn not in ("LS_" + x, "GND") and sp != sn
    assert parts_between(c, "LS_" + x, sp, "NT") and parts_between(c, "GND", sn, "NT")
    # PWM: timer 1 channel i+1 (PA8..10) drives the high side, its complement (PB13..15) the low side
    assert c.net_of("U1", "PA%d" % (8 + i)) == c.net_of("U2", "INH" + x)
    assert c.net_of("U1", "PB%d" % (13 + i)) == c.net_of("U2", "INL" + x)
    # amplifier output and phase voltage go to the ADC pins the firmware samples for this phase
    assert parts_between(c, c.net_of("U2", "SO" + x), c.net_of("U1", "PC%d" % i), "R")
    assert c.net_of("U1", "PA%d" % i) == "SENS_" + x


def test_current_sense_range_covers_the_drive():
    full_scale = 3.3 / 2 / (circuit_mod.SHUNT_OHMS * circuit_mod.CSA_GAIN)
    assert full_scale > 1.5 * 80


def test_bus_voltage_divider_reads_past_the_fault_limit():
    ratio = circuit_mod.VDIV_BOT / (circuit_mod.VDIV_TOP + circuit_mod.VDIV_BOT)
    assert 66.0 * ratio < 3.0            # the firmware's absolute limit still reads on scale
    assert 48.0 * ratio > 1.5            # and the working voltage uses more than half the range


# ---------------------------------------------------------------- safety chain
def test_emergency_stop_opens_the_driver_enable_in_hardware(circuit):
    c = circuit
    assert c.net_of("U1", "PB5") == "EN_GATE"
    assert parts_between(c, "EN_GATE", "ESTOP_A", "R")
    assert set(n for n in c.parts["J6"].conn.values() if n != "GND") == {"ESTOP_A", "DRV_EN"}
    assert c.net_of("U2", "ENABLE") == "DRV_EN"
    assert parts_between(c, "DRV_EN", "GND", "R"), "enable must be pulled down when the loop is open"
    assert c.net_of("U1", "PB12") == "ESTOP_SENSE" and parts_between(c, "DRV_EN", "ESTOP_SENSE", "R")


# ------------------------------------------------------------------ interfaces
def test_radio_link_is_crossed_over(circuit):
    c = circuit
    assert parts_between(c, c.net_of("U1", "PC10"), c.net_of("U3", "RXD0"), "R")     # MCU TX -> ESP RX
    assert parts_between(c, c.net_of("U3", "TXD0"), c.net_of("U1", "PC11"), "R")     # ESP TX -> MCU RX


@pytest.mark.parametrize("conn", ["J20", "J40"])
def test_usb_c_port_identifies_as_a_device(circuit, conn):
    c = circuit
    for cc in ("CC1", "CC2"):
        rs = parts_between(c, c.net_of(conn, cc), "GND", "R")
        assert len(rs) == 1 and str(rs[0].value).startswith("5.1k")


def test_supplies_of_every_ic_are_decoupled(circuit):
    c = circuit
    rails = {"+3V3", "+3V3A", "+3V3E", "+5V", "+12V", "VBUS", "VBUS_F"}
    for p in c.parts.values():
        if not p.ref.startswith("U"):
            continue
        for net in set(p.conn.values()) & rails:
            assert parts_between(c, net, "GND", "C"), "%s: no capacitor on %s" % (p.ref, net)


def test_unconnected_pins_are_declared_not_forgotten(circuit):
    for p in circuit.parts.values():
        assert set(p.conn) == set(p.type.pins), p.ref
    nc = [(p.ref, n) for p in circuit.parts.values() for n, net in p.conn.items() if net == NC]
    assert len(nc) < 40
