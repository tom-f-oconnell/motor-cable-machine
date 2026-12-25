"""Stand-alone regeneration clamp for a ready-made VESC controller on a mains supply.

It sits between the supply and the controller and does two things the controller cannot:

  input diode    stops current flowing back into the supply
  brake chopper  switches a power resistor across the bus when the bus voltage rises

The chopper is the one on the cmdrive board (comparator on the bus voltage against a 2.5 V
reference, gate driver, FET), with a 12 V rail of its own made by a second shunt reference.

Two variants of the same circuit:

  "smd"   for assembly by JLCPCB.  Uses only parts that are already in the cmdrive catalogue.
          Ideal diode (LM5050-1 and a FET) as on cmdrive.  There is no board layout yet.
  "tht"   through-hole parts on perfboard, bought loose.  The input diode is a KBPC5010 bridge
          rectifier bolted to the frame and wired off the board.

usage: python -m cmdrive.clamp <outdir>     writes the KiCad schematics and the BOM files
"""

import os
import sys

from . import parts as P
from .circuit import BRK_BOT, BRK_HYST, BRK_PULLUP, BRK_TOP, VREF_BRAKE
from .netlist import NC, Circuit

VARIANTS = ("smd", "tht")
BRK_PULLDOWN = 100e3        # holds the gate driver input low when the comparator is not powered
BRAKE_OHMS = 3.3            # external resistor, 100 W, on a metal plate
BUS_MIN = 44.0              # lowest supply voltage the 12 V rail is sized for
TVS_STANDOFF = 58.0

# 12 V rail: dropper from the bus into a 431 used as a shunt regulator.
#   variant: (dropper ohms, feedback top ohms, feedback bottom ohms, reference bias ohms)
RAIL = {
    "smd": (2 * 2.2e3, 33e3 + 4.7e3, 10e3, 4.7e3),      # 2 strings of 4 x 2.2k 0603 in parallel
    "tht": (3.9e3, 39e3, 10e3, 6.8e3),                  # one 2 W resistor
}
# worst-case supply current of each consumer on the 12 V rail, amps (data-sheet maxima)
LOAD_MAX = {
    "smd": {"LM393": 2.5e-3, "UCC27517": 0.2e-3},
    "tht": {"LM393": 2.5e-3, "TC4420": 1.5e-3},
}
REF_MIN_CURRENT = 1.0e-3    # a 431 needs this much cathode current to regulate
GATE_AND_LED = 1.6e-3       # while braking: LED and gate charge at a few kHz


def rail_volts(variant):
    _, top, bot, _ = RAIL[variant]
    return VREF_BRAKE * (1 + top / bot)


def thresholds(variant):
    """(turn-on, turn-off) bus voltage, from the resistor network around the comparator.

    Off (comparator output low, FET off): the hysteresis resistor hangs from the divider to ground.
    On  (output released): the output node sits on the pull-up, loaded by the pull-down at the gate
    driver input and by the hysteresis resistor.  Nothing else may load that node; the LED is on the
    driver output for that reason.
    """
    rail = rail_volts(variant)
    v_on = VREF_BRAKE * BRK_TOP * (1 / BRK_TOP + 1 / BRK_BOT + 1 / BRK_HYST)
    # output node voltage with the divider tap at the reference (the moment of switching off)
    g = 1 / BRK_PULLUP + 1 / BRK_PULLDOWN + 1 / BRK_HYST
    v_cmp = (rail / BRK_PULLUP + VREF_BRAKE / BRK_HYST) / g
    v_off = VREF_BRAKE + BRK_TOP * (VREF_BRAKE / BRK_BOT - (v_cmp - VREF_BRAKE) / BRK_HYST)
    return v_on, v_off


def rail_budget(variant, bus=BUS_MIN, braking=False):
    """(current the dropper delivers, worst-case current the rail needs), amps, at a bus voltage."""
    drop, top, bot, bias = RAIL[variant]
    rail = rail_volts(variant)
    have = (bus - rail) / drop
    need = sum(LOAD_MAX[variant].values()) + REF_MIN_CURRENT
    need += (rail - VREF_BRAKE) / bias                 # threshold reference
    need += rail / (top + bot)                         # regulator feedback divider
    # comparator pull-up: to ground through the output while off, into the pull-down while on
    need += rail / (BRK_PULLUP + BRK_PULLDOWN) + GATE_AND_LED if braking else rail / BRK_PULLUP
    return have, need


def dropper_watts(variant, bus=TVS_STANDOFF):
    return (bus - rail_volts(variant)) ** 2 / RAIL[variant][0]


def build(variant="smd"):
    assert variant in VARIANTS, variant
    smd = variant == "smd"
    c = Circuit("regenclamp_" + variant)
    S = c.sheet("clamp", "Regeneration clamp, %s" % ("JLCPCB assembly" if smd else "perfboard"))

    def r(value, a, b, **kw):
        watts = kw.pop("watts", 0.25)
        return c.add(P.R(value) if smd else P.R_THT(value, watts), S, _1=a, _2=b, **kw)

    def cap(value, volts, a, b, pkg="0603", **kw):
        return c.add(P.C(value, volts, pkg) if smd else P.C_THT(value, volts), S, _1=a, _2=b, **kw)

    # ------------------------------------------------------------- terminals
    c.add(P.WIREPAD, S, ref="J1", value="IN+", Pin_1="VIN")
    c.add(P.WIREPAD, S, ref="J2", value="IN-", Pin_1="GND")
    c.add(P.WIREPAD, S, ref="J3", value="OUT+", Pin_1="VBUS")
    c.add(P.WIREPAD, S, ref="J4", value="OUT-", Pin_1="GND")
    c.add(P.WIREPAD, S, ref="J5", value="R+", Pin_1="VBUS")
    c.add(P.WIREPAD, S, ref="J6", value="R-", Pin_1="BRK_SW")

    # ------------------------------------------------------------ input diode
    if smd:
        cap("1u", 100, "VIN", "GND", pkg="1206", vacross=60, near="U1.IN")
        # ideal diode: source on the supply side, body diode conducts until the controller turns the FET on
        c.add(P.FET, S, ref="Q1", G="ID_GATE", S="VIN", D="VBUS")
        c.add(P.ORING, S, ref="U1", IN="VIN", GATE="ID_GATE", OUT="VBUS", VS="ID_VS", GND="IDGND", OFF="IDGND")
        r("100", "VBUS", "ID_VS")
        cap("100n", 100, "ID_VS", "IDGND", vacross=60)
        # the controller's ground floats on two diodes so that reversed input leads cannot bias it
        c.add(P.D_SS510, S, ref="D1", K="VIN", A="IDGND", near="U1.GND")
        c.add(P.D_SS510, S, ref="D2", A="IDGND", K="GND", near="U1.GND")
        c.add(P.D_TVS58, S, ref="D3", K="VBUS", A="GND")
    else:
        # both halves of the bridge in parallel as one diode; its case is insulated, bolt it to the frame
        c.add(P.BRIDGE, S, ref="BR1", AC1="VIN", AC2="VIN", **{"+": "VBUS", "-": NC})
        c.add(P.D_TVS68, S, ref="D3", K="VBUS", A="GND")
    for i in range(2):
        c.add(P.CBULK, S, ref="CB%d" % (1 + i), **{"+": "VBUS", "-": "GND"})
    r("100k", "VBUS", "GND", note="bleed")

    # ---------------------------------------------------------- brake chopper
    fet = P.FET if smd else P.FET_TO220
    c.add(fet, S, ref="Q2", G="BRK_G", S="GND", D="BRK_SW")
    c.add(P.D_SS510 if smd else P.D_SB5100, S, ref="D4", A="BRK_SW", K="VBUS")   # resistor lead inductance
    r("4.7", "BRK_DRV", "BRK_G")
    r("10k", "BRK_G", "GND")
    # the smd variant has a thermostat link between the comparator and the driver; on the perfboard
    # the driver input is the comparator output itself (the thermostat goes in the mains line instead)
    cmd = "BRK_CMD" if smd else "BRK_CMP"
    if smd:
        c.add(P.GATE_DRV, S, ref="U3", VDD="+12V", GND="GND", OUT="BRK_DRV", **{"IN+": cmd, "IN-": "GND"})
    else:
        c.add(P.GATE_DRV_DIP, S, ref="U3", VDD="+12V", GND="GND", OUTPUT="BRK_DRV", INPUT=cmd, NC=NC)
    cap("1u", 50, "+12V", "GND", near="U3.VDD")
    # comparator: bus divider against 2.5 V, hysteresis through the 1M
    c.add(P.LM393 if smd else P.LM393_DIP, S, ref="U2", VCC="+12V", GND="GND", OUTA="BRK_CMP", OUTB=NC,
          **{"INA+": "BRK_DIV", "INA-": "VREF_F", "INB+": "GND", "INB-": "VREF_F"})
    cap("100n", 50, "+12V", "GND", near="U2.VCC")
    r("100k", "VBUS", "BRK_DIVM", near="U2.INA+")
    r("100k", "BRK_DIVM", "BRK_DIV")
    r("9.1k", "BRK_DIV", "GND")
    cap("1n", 50, "BRK_DIV", "GND")
    r("1M", "BRK_CMP", "BRK_DIV")
    r("10k", "+12V", "BRK_CMP")
    ref = P.REF431 if smd else P.REF431_TO92
    bias = "4.7k" if smd else "6.8k"
    c.add(ref, S, ref="U4", R="VREF_2V5", K="VREF_2V5", A="GND")
    r(bias, "+12V", "VREF_2V5")
    r("10k", "VREF_2V5", "VREF_F")
    cap("100n", 50, "VREF_F", "GND")
    if smd:
        # optional normally-closed thermostat on the brake resistor opens this link
        c.add(P.PH2, S, ref="J7", value="BRK THERMOSTAT", _1="BRK_CMP", _2="BRK_CMD", MP="GND")
        r("0", "BRK_CMP", "BRK_CMD", note="remove when a thermostat is fitted to J7")
    r("100k", cmd, "GND")
    cap("1n", 50, cmd, "GND", near="U3")
    # LED on the driver output, not on the comparator node (it would shift the turn-off threshold)
    r("10k", "BRK_DRV", "BRK_LED")
    c.add(P.LED_RED if smd else P.LED_THT, S, ref="D5", value="BRAKE", A="BRK_LED", K="GND")

    # ----------------------------------------------------------------- 12 V rail
    if smd:
        for s in "AB":                       # 0603 resistors: spread 0.5 W over eight of them
            nodes = ["VBUS", "DRP_%s1" % s, "DRP_%s2" % s, "DRP_%s3" % s, "+12V"]
            for a, b in zip(nodes, nodes[1:]):
                r("2.2k", a, b)
        c.add(P.REF431, S, ref="U5", R="REG_FB", K="+12V", A="GND")
        r("33k", "+12V", "REG_FBM")
        r("4.7k", "REG_FBM", "REG_FB")
        r("10k", "REG_FB", "GND")
        cap("10u", 25, "+12V", "GND", pkg="0805", near="U5.K")
    else:
        r("3.9k", "VBUS", "+12V", watts=2, note="runs warm: about 0.5 W")
        c.add(P.REF431_TO92, S, ref="U5", R="REG_FB", K="+12V", A="GND")
        r("39k", "+12V", "REG_FB")
        r("10k", "REG_FB", "GND")
        c.add(P.CP_THT_10U, S, **{"+": "+12V", "-": "GND"})

    _declare_voltages(c)
    return c


def _declare_voltages(c):
    for n in c.nets():
        if n == "GND":
            c.volts(0, 0, n)
        elif n == "VIN":
            c.volts(-60, 60, n)             # reversed leads are survivable
        elif n == "IDGND":
            c.volts(-60, 1, n)
        elif n in ("VBUS", "BRK_SW", "BRK_DIVM") or n.startswith("DRP_"):
            c.volts(-1, 60, n)
        elif n in ("ID_GATE", "ID_VS"):
            c.volts(-1, 75, n)
        elif n in ("VREF_2V5", "VREF_F", "BRK_DIV", "REG_FB"):
            c.volts(0, 3.6, n)
        else:
            c.volts(0, 15, n)


def wiring_list(c):
    """The circuit as a point-to-point wiring list (markdown): one line per net, most-connected first.
    This is what you work from on perfboard."""
    def pin(ref, num):
        part = c.parts[ref]
        name = part.type.pins[num]
        if ref.startswith("J"):
            return "%s (%s)" % (ref, part.value)
        if len(part.type.pins) > 4:
            return "%s pin %s (%s)" % (ref, num, name)          # ICs: by pin number
        if name in (num, "~"):
            return ref                                         # resistors, ceramics: either way round
        # transistors, references, diodes, electrolytics: by function, because pin numbering of
        # TO-92 and TO-220 parts differs between manufacturers
        return "%s %s" % (ref, {"R": "REF", "A": "anode", "K": "cathode", "G": "gate", "D": "drain",
                                "S": "source"}.get(name, name))

    lines = ["# %s: wiring list" % c.name, "",
             "Generated from hw/cmdrive/clamp.py. Every pin on a line is joined to every other pin on that line.",
             "Pins not listed are left unconnected. A resistor or ceramic capacitor appears on two lines,",
             "one for each end. Look up the pin order of Q2, U4 and U5 in the data sheet of the part you bought.",
             "", "| Net | Pins |", "|---|---|"]
    nets = sorted(c.nets().items(), key=lambda kv: (-len(kv[1]), kv[0]))
    for net, pins in nets:
        lines.append("| %s | %s |" % (net, ", ".join(pin(r, n) for r, n in pins)))
    lines += ["", "| Part | Value | What it is |", "|---|---|---|"]
    for p in c.parts.values():
        lines.append("| %s | %s | %s |" % (p.ref, p.value, p.type.desc + (". " + p.note if p.note else "")))
    return "\n".join(lines) + "\n"


def write(outdir):
    """Schematics (one KiCad project per variant) and BOM files; returns the files written."""
    from . import fab, schematic

    files = []
    for v in VARIANTS:
        c = build(v)
        problems = c.check()
        if problems:
            raise SystemExit("\n".join(problems))
        files.append(schematic.write(
            c, os.path.join(outdir, "kicad"), title="%s - regeneration clamp" % c.name,
            source="hw/cmdrive/clamp.py"))
        bom = os.path.join(outdir, "%s_bom.csv" % c.name)
        hand = os.path.join(outdir, "%s_hand_parts.csv" % c.name)
        fab.write_bom(c, bom, hand)
        if v == "tht":
            os.remove(bom)                   # nothing is machine-assembled
            wl = os.path.join(outdir, "%s_wiring.md" % c.name)
            with open(wl, "w") as f:
                f.write(wiring_list(c))
            files.append(wl)
        else:
            files.append(bom)
        files.append(hand)
    return files


if __name__ == "__main__":
    for f in write(sys.argv[1] if len(sys.argv) > 1 else "out/clamp"):
        print(f)
    for v in VARIANTS:
        on, off = thresholds(v)
        have, need = rail_budget(v)
        print("%s: chopper on at %.1f V, off at %.1f V; 12 V rail %.2f V, %.1f mA available / %.1f mA needed "
              "at %g V; dropper %.2f W at %g V" % (v, on, off, rail_volts(v), have * 1e3, need * 1e3, BUS_MIN,
                                                   dropper_watts(v), TVS_STANDOFF))
