"""Part catalogue: every component type on the board, with its JLCPCB part number.

Symbols and footprints live in hw/lib:
  easyeda.*  converted from JLCPCB's own library by C-number (easyeda2kicad), so the
             land pattern is the one JLCPCB places that exact part on
  generic.*  stock KiCad resistor/capacitor/header symbols and footprints
  local.*    drawn for this board (hw/tools/build_libs.py)

``jlc`` says how the part gets onto the board:
  basic / pref  JLCPCB assembles it, no per-part setup fee
  ext           JLCPCB assembles it, one setup fee per distinct part
  hand          through-hole or optional: not in the assembly order, you solder it
  none          not a purchased part (wire pads, sense taps, mounting holes)
"""

import os
from collections import OrderedDict

from .netlist import PartType
from .sexpr import find, findall, loads

LIBDIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib")

_symlib = {}


def symbol_lib(lib):
    if lib not in _symlib:
        tree = loads(open(os.path.join(LIBDIR, lib + ".kicad_sym")).read())
        _symlib[lib] = OrderedDict((s[1], s) for s in findall(tree, "symbol"))
    return _symlib[lib]


def symbol_pins(lib, name):
    sym = symbol_lib(lib)[name]
    pins = []
    for unit in findall(sym, "symbol"):
        for pin in findall(unit, "pin"):
            pins.append((str(find(pin, "number")[1]), str(find(pin, "name")[1])))

    def key(p):
        try:
            return (0, int(p[0]), "")
        except ValueError:
            return (1, 0, p[0])

    return OrderedDict(sorted(pins, key=key))


def symbol_prop(lib, name, prop):
    for p in findall(symbol_lib(lib)[name], "property"):
        if p[1] == prop:
            return str(p[2])
    return None


def ee(key, sym, lcsc, mpn, desc, jlc="ext", prefix="U", pin_names=None, lib_lcsc=None, **kw):
    """A part whose symbol and footprint came from JLCPCB's library.

    ``lib_lcsc`` names the C-number the library entry was fetched under when the part is
    ordered under another one (same device, different packaging).
    """
    pins = symbol_pins("easyeda", sym)
    if pin_names:  # give meaningful names to pins the library left as "1", "2"
        for num, nm in pin_names.items():
            assert num in pins, (key, num)
            pins[num] = nm
    fp = symbol_prop("easyeda", sym, "Footprint")
    assert symbol_prop("easyeda", sym, "LCSC Part") == (lib_lcsc or lcsc), (key, lcsc)
    return PartType(key, desc, "easyeda:" + sym, fp, pins, lcsc=lcsc, mpn=mpn, jlc=jlc, prefix=prefix, **kw)


# ---------------------------------------------------------------- passives
# value -> (LCSC number, library class). All checked against the live JLCPCB library by
# `make check-stock` (hw/cmdrive/jlc.py), which also confirms the description matches.
_R0603 = {
    "0": "C21189", "2.2": "C22939", "4.7": "C23164", "47": "C23182", "100": "C22775", "120": "C22787",
    "220": "C22962", "330": "C23138", "1k": "C21190", "2.2k": "C4190", "4.7k": "C23162", "5.1k": "C23186",
    "9.1k": "C23260", "10k": "C25804", "33k": "C4216", "49.9k": "C23184", "56k": "C23206",
    "100k": "C25803", "200k": "C25811", "1M": "C22935",
}
# (value, volts, package) -> (LCSC, class, dielectric)
_C = {
    ("18p", 50, "0603"): ("C1647", "basic", "C0G"),
    ("470p", 50, "0603"): ("C1620", "basic", "X7R"),
    ("1n", 50, "0603"): ("C1588", "basic", "X7R"),
    ("2.2n", 50, "0603"): ("C1604", "basic", "X7R"),
    ("10n", 50, "0603"): ("C57112", "basic", "X7R"),
    ("100n", 50, "0603"): ("C14663", "basic", "X7R"),
    ("1u", 50, "0603"): ("C15849", "basic", "X5R"),
    ("2.2u", 16, "0603"): ("C23630", "basic", "X5R"),
    ("4.7u", 16, "0603"): ("C19666", "basic", "X5R"),
    ("10u", 25, "0805"): ("C15850", "basic", "X5R"),
    ("22u", 25, "1206"): ("C12891", "basic", "X5R"),
    ("47n", 100, "0603"): ("C307354", "ext", "X7R"),
    ("100n", 100, "0603"): ("C113803", "ext", "X7R"),
    ("1u", 100, "1206"): ("C70463", "ext", "X7R"),
    ("4.7u", 100, "1210"): ("C337978", "ext", "X7R"),
}
_PKG_FP = {"0603": "1608Metric", "0805": "2012Metric", "1206": "3216Metric", "1210": "3225Metric"}
_cache = {}


def R(value):
    key = "R_%s" % value
    if key not in _cache:
        _cache[key] = PartType(key, "%sΩ 1%% 0603 thick film" % value, "generic:R",
                               "generic:R_0603_1608Metric", {"1": "1", "2": "2"},
                               lcsc=_R0603[value], mpn="0603WAF", jlc="basic", value=value, prefix="R")
    return _cache[key]


def C(value, volts, pkg="0603"):
    lcsc, cls, diel = _C[(value, volts, pkg)]
    key = "C_%s_%dV_%s" % (value, volts, pkg)
    if key not in _cache:
        _cache[key] = PartType(key, "%sF %d V %s %s MLCC" % (value, volts, diel, pkg), "generic:C",
                               "generic:C_%s_%s" % (pkg, _PKG_FP[pkg]), {"1": "1", "2": "2"},
                               lcsc=lcsc, jlc=cls, value="%s/%dV" % (value, volts), prefix="C", vmax=volts)
    return _cache[key]


# ------------------------------------------------------------- semiconductors
STM32F405 = ee("STM32F405", "STM32F405RGT6", "C2054141", "STM32F405RGT6TR",
               "MCU, Cortex-M4F 168 MHz, 1 MB flash, LQFP-64 (runs VESC firmware)",
               lib_lcsc="C15742", extra={"alt": "C15742 is the same chip in trays, cheaper when in stock"})
DRV8353S = ee("DRV8353S", "DRV8353SRTAR", "C701785", "DRV8353SRTAR",
              "100 V three-phase smart gate driver, 3 current-sense amplifiers, SPI, WQFN-40")
FET = ee("FET_TOLL_100V", "SP010N01BGHTO", "C22385350", "SP010N01BGHTO",
         "N-MOSFET 100 V, 1.1 mΩ typ / 1.3 mΩ max, Qg 196 nC, TOLL", prefix="Q",
         extra={"alt": "HYG015N10NS1TA (C2979263), same footprint"})
ESP32C3 = ee("ESP32C3", "ESP32-C3-MINI-1-N4", "C2838502", "ESP32-C3-MINI-1-N4",
             "Wi-Fi + Bluetooth LE module, 4 MB flash, PCB antenna")
BUCK = ee("LMR38010", "LMR38010SDDAR", "C5219310", "LMR38010SDDAR",
          "80 V 1 A synchronous buck regulator, SO-8 PowerPAD")
LDO33 = ee("RT9013_33", "RT9013-33GB", "C47773", "RT9013-33GB", "3.3 V 500 mA LDO, SOT-23-5")
NAU7802 = ee("NAU7802", "NAU7802SGI", "C2614351", "NAU7802SGI",
             "24-bit bridge (load cell) ADC with PGA, I2C, SOP-16")
CAN_XCVR = ee("SN65HVD230", "SN65HVD230DR", "C12084", "SN65HVD230DR", "3.3 V CAN transceiver, SOIC-8", jlc="pref")
ORING = ee("LM5050_1", "LM5050MKX-1_NOPB", "C473393", "LM5050MKX-1/NOPB",
           "Ideal-diode (OR-ing) FET controller, 5-75 V, TSOT-23-6")
LM393 = ee("LM393", "LM393DR2G", "C7955", "LM393DR2G", "Dual comparator, open collector, SOIC-8", jlc="basic",
           pin_names={"1": "OUTA", "2": "INA-", "3": "INA+", "4": "GND", "5": "INB+", "6": "INB-", "7": "OUTB",
                      "8": "VCC"})
GATE_DRV = ee("UCC27517", "UCC27517DBVR", "C99395", "UCC27517DBVR", "4 A single low-side gate driver, SOT-23-5")
REF431 = ee("CJ431", "CJ431_C3113", "C3113", "CJ431", "2.5 V shunt reference 0.5 %, SOT-23 (pin 1 REF, 2 K, 3 A)",
            jlc="basic")
USB_ESD = ee("USBLC6", "USBLC6-2SC6_C2687116", "C2687116", "USBLC6-2SC6", "USB data-line ESD protection, SOT-23-6",
             pin_names={"1": "IO1A", "2": "GND", "3": "IO2A", "4": "IO2B", "5": "VBUS", "6": "IO1B"})
D_SS510 = ee("SS510", "SS510_C65010", "C65010", "SS510", "Schottky 100 V 5 A, SMA", prefix="D")
D_TVS58 = ee("SMDJ58A", "SMDJ58A_C511915", "C511915", "SMDJ58A", "TVS 58 V stand-off, 3 kW, SMC", prefix="D")
D_B5819 = ee("B5819W", "B5819W_C8598", "C8598", "B5819W", "Schottky 40 V 1 A, SOD-123", jlc="basic", prefix="D",
             pin_names={"1": "K", "2": "A"})
NFET_SIG = ee("2N7002", "2N7002", "C8545", "2N7002", "N-MOSFET 60 V 115 mA, SOT-23", jlc="basic", prefix="Q")
NFET_FAN = ee("AO3400A", "AO3400A", "C20917", "AO3400A", "N-MOSFET 30 V 5.7 A, SOT-23", jlc="basic", prefix="Q")
LED_RED = ee("LED_RED", "KT-0603R", "C2286", "KT-0603R", "LED red 0603", jlc="basic", prefix="D")
LED_GRN = ee("LED_GRN", "FC-D1608UGK-520D10", "C84267", "NCD0603G1", "LED green 0603", prefix="D")

# ------------------------------------------------------- passives with own symbol
XTAL8M = ee("XTAL_8MHZ", "DSX321G8MHz", "C57131", "1C208000BC0R", "Crystal 8 MHz, 12 pF, 3225", prefix="Y",
            pin_names={"1": "X1", "2": "GND", "3": "X2", "4": "GND"})
SHUNT = ee("SHUNT_1M", "HOJLR2512-3W-1MR-1%", "C2903470", "HoJLR2512-3W-1mR-1%",
           "Current shunt 1 mΩ 1 % 3 W, 2512", prefix="R", value="1mΩ")
CBULK = ee("CBULK", "NXH100VB470M16*31.5LO", "C18164658", "NXH100VB470M16*31.5",
           "Electrolytic 470 µF 100 V, 33 mΩ, 2.4 A ripple, 16x31.5 mm radial", jlc="hand", prefix="C",
           value="470u/100V", vmax=100, pin_names={"1": "+", "2": "-"})
L33U = ee("L_33U", "SWPA8040S330MT", "C83467", "SWPA8040S330MT", "Inductor 33 µH 1.8 A shielded, 8x8 mm",
          prefix="L", value="33µH")
NTC10K = ee("NTC_10K", "NCP18XH103F03RB", "C13564", "NCP18XH103F03RB", "NTC 10 kΩ B=3380 K, 0603", prefix="RT",
            value="10k NTC")
FERRITE = ee("FERRITE", "GZ1608D601TF", "C1002", "GZ1608D601TF", "Ferrite bead 600 Ω @ 100 MHz, 0603",
             jlc="basic", prefix="FB", value="600R")

# ------------------------------------------------------------------ connectors
USBC = ee("USB_C", "TYPE-C-31-M-12", "C165948", "TYPE-C-31-M-12", "USB-C receptacle, 16 pin, USB 2.0", prefix="J")
BUTTON = ee("BUTTON", "TS-1187A-B-A-B", "C318884", "TS-1187A-B-A-B", "Tactile switch 5.1x5.1 mm", jlc="basic",
            prefix="SW", pin_names={"1": "A", "2": "A", "3": "B", "4": "B"})
PH2 = ee("PH_2P", "XY-S2B-PH-SM4-TB", "C54582899", "XY-S2B-PH-SM4-TB", "JST-PH compatible 2-pin, SMD side entry",
         prefix="J", pin_names={"3": "MP", "4": "MP"})
PH4 = ee("PH_4P", "S4B-PH-SM4-TB", "C265102", "S4B-PH-SM4-TB(LF)(SN)", "JST PH 4-pin, SMD side entry", prefix="J",
         pin_names={"5": "MP", "6": "MP"})
PH6 = ee("PH_6P", "S6B-PH-SM4-TB", "C265405", "S6B-PH-SM4-TB(LF)(SN)", "JST PH 6-pin, SMD side entry", prefix="J",
         pin_names={"7": "MP", "8": "MP"})
PH8 = ee("PH_8P", "S8B-PH-SM4-TB", "C265121", "S8B-PH-SM4-TB(LF)(SN)", "JST PH 8-pin, SMD side entry", prefix="J",
         pin_names={"9": "MP", "10": "MP"})


def _generic(key, desc, sym, fp, npins, jlc, prefix, value):
    pins = symbol_pins("generic", sym) if npins else OrderedDict()
    assert len(pins) == npins, (key, pins)
    return PartType(key, desc, "generic:" + sym, fp, pins, jlc=jlc, prefix=prefix, value=value)


WIREPAD = _generic("WIREPAD", "Solder pad for 10-12 AWG wire", "Conn_01x01", "local:WirePad_D3.2mm_OD7mm", 1,
                   "none", "J", "wire")
WIREPAD_S = _generic("WIREPAD_S", "Solder pad for 14-16 AWG wire", "Conn_01x01", "local:WirePad_D2.2mm_OD5mm", 1,
                     "none", "J", "wire")
SENSETAP = _generic("SENSETAP", "Kelvin sense tap (copper only)", "NetTie_2", "local:SenseTap", 2, "none", "NT",
                    "tap")
JUMPER = _generic("JUMPER", "Two pads to short with tweezers", "NetTie_2", "local:JumperPads", 2, "none", "JP",
                  "short")
HDR5 = _generic("HDR_5", "Pin header 1x5, 2.54 mm (not fitted)", "Conn_01x05",
                "generic:PinHeader_1x05_P2.54mm_Vertical", 5, "hand", "J", "1x5")
HDR6 = _generic("HDR_6", "Pin header 1x6, 2.54 mm (not fitted)", "Conn_01x06",
                "generic:PinHeader_1x06_P2.54mm_Vertical", 6, "hand", "J", "1x6")
HDR10 = _generic("HDR_10", "Pin header 1x10, 2.54 mm (not fitted)", "Conn_01x10",
                 "generic:PinHeader_1x10_P2.54mm_Vertical", 10, "hand", "J", "1x10")
HOLE_M3 = _generic("HOLE_M3", "Mounting hole 3.2 mm", "MountingHole", "generic:MountingHole_3.2mm_M3", 0, "none",
                   "H", "M3")
FIDUCIAL = _generic("FIDUCIAL", "Fiducial 1 mm", "Fiducial", "generic:Fiducial_1mm_Mask2mm", 0, "none", "FID",
                    "fid")


# ---------------------------------------- through-hole parts (perfboard regeneration clamp)
# Bought loose and soldered by hand, so the class is always "hand".  The LCSC numbers are what
# `make check-stock-clamp` looks up; every one of these is a standard part that DigiKey and Mouser
# also stock under the same manufacturer part number.
def tht(key, desc, sym, fp, lcsc, mpn, prefix, value=None, pin_names=None, lib="generic", **kw):
    pins = symbol_pins(lib, sym)
    for num, nm in (pin_names or {}).items():
        assert num in pins, (key, num)
        pins[num] = nm
    return PartType(key, desc, "%s:%s" % (lib, sym), "generic:" + fp, pins, lcsc=lcsc, mpn=mpn, jlc="hand",
                    prefix=prefix, value=value, **kw)


def R_THT(value, watts=0.25):
    key = "RT_%s_%gW" % (value, watts)
    if key not in _cache:
        fp = ("R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal" if watts <= 0.25
              else "R_Axial_DIN0414_L11.9mm_D4.5mm_P15.24mm_Horizontal")
        desc = ("%sΩ 1 %% metal film, 1/4 W axial" % value if watts <= 0.25
                else "%sΩ 5 %% metal oxide, %g W axial" % (value, watts))
        _cache[key] = tht(key, desc, "R", fp, None, "", "R", value=value if watts <= 0.25 else "%s %gW" % (value, watts))
    return _cache[key]


def C_THT(value, volts):
    key = "CT_%s_%dV" % (value, volts)
    if key not in _cache:
        _cache[key] = tht(key, "%sF %d V ceramic, 5 mm pitch" % (value, volts), "C", "C_Disc_D5.0mm_W2.5mm_P5.00mm",
                          None, "", "C", value="%s/%dV" % (value, volts), vmax=volts)
    return _cache[key]


FET_TO220 = tht("FET_TO220_100V", "N-MOSFET 100 V, 4.5 mΩ max, Qg 150 nC typ, TO-220", "Q_NMOS_GDS",
                "TO-220-3_Vertical", "C2650", "IRFB4110PBF", "Q")
LM393_DIP = PartType("LM393_DIP", "Dual comparator, open collector, DIP-8", LM393.symbol, "generic:DIP-8_W7.62mm",
                     LM393.pins, lcsc="C5209", mpn="LM393P", jlc="hand")
REF431_TO92 = tht("TL431_TO92", "2.5 V shunt reference 1 %, TO-92 (check the pin order in your part's data sheet)",
                  "TL431LP", "TO-92_Inline", "C80098", "TL431ACLPR", "U", pin_names={"1": "R"})
GATE_DRV_DIP = tht("TC4420", "6 A single low-side gate driver, non-inverting, DIP-8", "TC4422", "DIP-8_W7.62mm",
                   "C48733", "TC4420CPA", "U", value="TC4420CPA")
D_SB5100 = tht("SB5100", "Schottky 100 V 5 A, DO-201AD axial", "D_Schottky", "D_DO-201AD_P15.24mm_Horizontal",
               "C417544", "SB5100", "D")
D_TVS68 = tht("1.5KE68A", "TVS 58.1 V stand-off, 1.5 kW, DO-201 axial, unidirectional", "D_Zener",
              "D_DO-201AD_P15.24mm_Horizontal", "C2959735", "1.5KE68A", "D")
LED_THT = tht("LED_RED_5MM", "LED red 5 mm", "LED", "LED_D5.0mm", None, "", "D", value="red 5 mm")
BRIDGE = tht("KBPC5010", "Bridge rectifier 50 A 1000 V, insulated metal case, 6.3 mm tabs (used as the input diode)",
             "D_Bridge_+AA-", "Diode_Bridge_GeneSiC_KBPC_T", "C2940149", "KBPC5010", "BR",
             pin_names={"2": "AC1", "3": "AC2"})
CP_THT_10U = tht("CP_10u_50V", "Electrolytic 10 µF 50 V, radial 5 mm", "C_Polarized", "CP_Radial_D5.0mm_P2.00mm",
                 None, "", "C", value="10u/50V", vmax=50, pin_names={"1": "+", "2": "-"})
