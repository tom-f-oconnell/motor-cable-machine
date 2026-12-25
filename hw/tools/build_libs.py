#!/usr/bin/env python3
"""Build the small project-local libraries in hw/lib from a KiCad 7 install.

  generic.kicad_sym / generic.pretty  copies of a few stock KiCad symbols and footprints
  local.pretty                        footprints drawn for this board (wire pads, sense taps)

The results are committed, so this only needs re-running when the lists below change.
usage: build_libs.py <kicad share dir>   (e.g. .tools/kicad/usr/share/kicad)
       build_libs.py fix-easyeda         (after fetching parts with easyeda2kicad)
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from cmdrive.sexpr import Q, dumps, findall, loads  # noqa: E402

LIB = os.path.join(os.path.dirname(HERE), "lib")

SYMBOLS = {
    "Device": ["R", "C", "NetTie_2"],
    "Connector_Generic": ["Conn_01x01", "Conn_01x05", "Conn_01x06", "Conn_01x10"],
    "Mechanical": ["MountingHole", "Fiducial"],
}
# through-hole parts of the perfboard regeneration clamp (hw/cmdrive/clamp.py); appended after the
# lists above so that the order of the existing library entries does not change
SYMBOLS_THT = {
    "Device": ["Q_NMOS_GDS", "D_Schottky", "D_Zener", "C_Polarized", "LED", "D_Bridge_+AA-"],
    "Reference_Voltage": ["TL431LP"],
    "Driver_FET": ["TC4422"],
}
FOOTPRINTS = {
    "Resistor_SMD": ["R_0603_1608Metric", "R_1206_3216Metric"],
    "Capacitor_SMD": ["C_0603_1608Metric", "C_0805_2012Metric", "C_1206_3216Metric", "C_1210_3225Metric"],
    "Connector_PinHeader_2.54mm": ["PinHeader_1x05_P2.54mm_Vertical", "PinHeader_1x06_P2.54mm_Vertical",
                                   "PinHeader_1x10_P2.54mm_Vertical"],
    "MountingHole": ["MountingHole_3.2mm_M3"],
    "Fiducial": ["Fiducial_1mm_Mask2mm"],
    # perfboard clamp: only named in the schematic, there is no board for these
    "Resistor_THT": ["R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal",
                     "R_Axial_DIN0414_L11.9mm_D4.5mm_P15.24mm_Horizontal"],
    "Capacitor_THT": ["C_Disc_D5.0mm_W2.5mm_P5.00mm", "CP_Radial_D5.0mm_P2.00mm"],
    "Package_TO_SOT_THT": ["TO-220-3_Vertical", "TO-92_Inline"],
    "Package_DIP": ["DIP-8_W7.62mm"],
    "Diode_THT": ["D_DO-201AD_P15.24mm_Horizontal", "Diode_Bridge_GeneSiC_KBPC_T"],
    "LED_THT": ["LED_D5.0mm"],
}


def wire_pad(name, drill, pad, label):
    """Plated hole for soldering a heavy wire; copper on every layer."""
    r = pad / 2 + 0.6
    return """(footprint "%(name)s" (version 20221018) (generator cmdrive)
  (layer "F.Cu")
  (descr "Solder pad for %(label)s wire, %(drill)g mm hole, %(pad)g mm pad")
  (attr exclude_from_pos_files exclude_from_bom)
  (fp_text reference "REF**" (at 0 %(ty)g) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
  (fp_text value "%(name)s" (at 0 %(vy)g) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
  (fp_circle (center 0 0) (end %(r)g 0) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))
  (fp_circle (center 0 0) (end %(r)g 0) (stroke (width 0.05) (type solid)) (fill none) (layer "B.CrtYd"))
  (pad "1" thru_hole circle (at 0 0) (size %(pad)g %(pad)g) (drill %(drill)g) (layers "*.Cu" "*.Mask"))
)
""" % dict(name=name, drill=drill, pad=pad, label=label, r=r, ty=-(pad / 2 + 1.2), vy=pad / 2 + 1.2)


def sense_tap(name):
    """Net tie for Kelvin sensing.

    Pad 1 (the power net) is placed straddling the edge of the power pad: 0.4 mm on it, 0.4 mm off it.
    Pad 2 (the sense net) carries on from there, so the sense trace starts 0.35 mm clear of the power pad.
    The two pads overlap by 0.1 mm; KiCad accepts that short because they form a net-tie group.
    """
    return """(footprint "%(name)s" (version 20221018) (generator cmdrive)
  (layer "F.Cu")
  (descr "Kelvin sense tap: pad 1 straddles the edge of the power pad, pad 2 starts the sense trace")
  (attr exclude_from_pos_files exclude_from_bom)
  (net_tie_pad_groups "1, 2")
  (fp_text reference "REF**" (at 0 -1.1) (layer "F.Fab") (effects (font (size 0.5 0.5) (thickness 0.08))))
  (fp_text value "%(name)s" (at 0 1.1) (layer "F.Fab") (effects (font (size 0.5 0.5) (thickness 0.08))))
  (pad "1" smd rect (at -0.375 0) (size 0.85 0.3) (layers "F.Cu"))
  (pad "2" smd rect (at 0.375 0) (size 0.85 0.3) (layers "F.Cu"))
)
""" % dict(name=name)


def jumper_pads(name):
    """Two bare pads to bridge with tweezers (boot/reset straps that are needed once in a blue moon)."""
    return """(footprint "%(name)s" (version 20221018) (generator cmdrive)
  (layer "F.Cu")
  (descr "Two pads 1.0 x 1.4 mm, 0.6 mm apart, for a temporary short")
  (attr exclude_from_pos_files exclude_from_bom)
  (fp_text reference "REF**" (at 0 -1.6) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))
  (fp_text value "%(name)s" (at 0 1.7) (layer "F.Fab") (effects (font (size 0.6 0.6) (thickness 0.1))))
  (fp_rect (start -1.5 -0.9) (end 1.5 0.9) (stroke (width 0.12) (type solid)) (fill none) (layer "F.SilkS"))
  (fp_rect (start -1.6 -1.0) (end 1.6 1.0) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))
  (pad "1" smd rect (at -0.8 0) (size 1.0 1.4) (layers "F.Cu" "F.Mask"))
  (pad "2" smd rect (at 0.8 0) (size 1.0 1.4) (layers "F.Cu" "F.Mask"))
)
""" % dict(name=name)


def number_thermal_vias(text):
    """Plated holes drawn inside an exposed pad come without a pad number, so KiCad sees them as
    unconnected copper touching the pad.  Give each the number of the surface pad it sits in."""
    import re

    smd = []
    for m in re.finditer(r'\(pad "?([^" ]+)"? smd \w+ \(at ([-\d.]+) ([-\d.]+)[^)]*\) \(size ([\d.]+) ([\d.]+)\)', text):
        num, x, y, w, h = m.group(1), *[float(v) for v in m.groups()[1:]]
        smd.append((num, x - w / 2, y - h / 2, x + w / 2, y + h / 2))

    def fix(m):
        x, y = float(m.group(1)), float(m.group(2))
        for num, x0, y0, x1, y1 in smd:
            if x0 < x < x1 and y0 < y < y1:
                return '(pad "%s" thru_hole circle (at %s %s' % (num, m.group(1), m.group(2))
        return m.group(0)

    return re.sub(r'\(pad "?"? thru_hole circle \(at ([-\d.]+) ([-\d.]+)', fix, text)


# silkscreen that would land beyond the board edge for parts mounted flush with it: (y min, y max)
SILK_LIMITS = {"USB-C_SMD-TYPE-C-31-M-12_1": (None, 3.6), "WIFIM-SMD_ESP32-C3-MINI-1": (-10.6, None)}


def tidy_silk(name, text):
    """Remove silkscreen that cannot be printed: pin-1 dots 0.06 mm across or sitting on a pad, and
    outlines that overhang the board edge on edge-mounted parts (those are cut back to the limit)."""
    import re

    text = re.sub(r"\n\s*\(fp_circle [^\n]*\(layer \"?F\.SilkS\"?\) \(width 0\.0\d+\)[^\n]*", "", text)
    pads = []
    for m in re.finditer(r'\(pad "?[^" ]*"? \w+ \w+ \(at ([-\d.]+) ([-\d.]+)( [-\d.]+)?\) \(size ([\d.]+) ([\d.]+)\)', text):
        x, y, w, h = (float(m.group(i)) for i in (1, 2, 4, 5))
        if m.group(3) and round(float(m.group(3))) % 180 == 90:
            w, h = h, w
        pads.append((x - w / 2 - 0.15, y - h / 2 - 0.15, x + w / 2 + 0.15, y + h / 2 + 0.15))

    def dot(m):
        x, y = float(m.group(1)), float(m.group(2))
        on_pad = any(x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in pads)
        return "" if on_pad else m.group(0)         # a mark printed onto a solder pad is no mark

    text = re.sub(r"\n\s*\(fp_circle \(center ([-\d.]+) ([-\d.]+)\) [^\n]*\(layer \"?F\.SilkS\"?\)[^\n]*", dot, text)
    lo, hi = SILK_LIMITS.get(name, (None, None))
    if lo is None and hi is None:
        return text

    def clamp(v):
        if lo is not None and v < lo:
            return lo
        if hi is not None and v > hi:
            return hi
        return v

    def line(m):
        x0, y0, x1, y1 = (float(v) for v in m.group(1, 2, 3, 4))
        c0, c1 = clamp(y0), clamp(y1)
        if c0 == y0 and c1 == y1:
            return m.group(0)
        # keep the true outline on the fabrication layer (it also defines the courtyard)
        out = "\n\t(fp_line (start %.2f %.2f) (end %.2f %.2f) (layer F.Fab) (width 0.1))" % (x0, y0, x1, y1)
        if abs(c1 - c0) + abs(x1 - x0) > 0.1 and not (c0 != y0 and c1 != y1):
            out += "\n\t(fp_line (start %.2f %.2f) (end %.2f %.2f) (layer F.SilkS)%s" % (x0, c0, x1, c1, m.group(5))
        return out

    return re.sub(r"\n\s*\(fp_line \(start ([-\d.]+) ([-\d.]+)\) \(end ([-\d.]+) ([-\d.]+)\) \(layer \"?F\.SilkS\"?\)([^\n]*)",
                  line, text)


def fix_easyeda_footprints():
    """Tidy the footprints converted from JLCPCB's library (idempotent):

    * replace the courtyard with a plain rectangle around pads and body (many have none or a
      degenerate one, which defeats KiCad's overlap check);
    * turn copper-less locating holes drawn as plated pads into non-plated holes;
    * connect the thermal vias drawn inside exposed pads to that pad;
    * drop silkscreen that cannot be printed (see tidy_silk).
    """
    import glob
    import re

    from cmdrive import fpgeom

    for path in sorted(glob.glob(os.path.join(LIB, "easyeda.pretty", "*.kicad_mod"))):
        text = open(path).read()
        # drop existing courtyard graphics (single-line s-expressions in these files)
        text = re.sub(r"\n\s*\(fp_(?:line|circle|rect|arc|poly) [^\n]*\(layer \"?F\.CrtYd\"?\)[^\n]*", "", text)

        def npth(m):
            size = [float(v) for v in m.group(2).split()]
            drill = m.group(3).split()
            d = float(drill[-1]) if drill[0] != "oval" else min(float(drill[1]), float(drill[2]))
            if d >= min(size) - 1e-6:
                return '(pad "" np_thru_hole circle%s(size %s) (drill %s) (layers *.Cu *.Mask))' % (
                    m.group(1), m.group(2), m.group(3))
            return m.group(0)

        text = re.sub(r'\(pad "?"? thru_hole circle( \(at [^)]*\) )\(size ([^)]*)\) \(drill ([^)]*)\) \(layers [^)]*\)\)',
                      npth, text)
        text = number_thermal_vias(text)
        text = tidy_silk(os.path.basename(path)[:-10], text)
        name = os.path.basename(path)[:-10]
        tmp = path + ".tmp"
        open(tmp, "w").write(text)
        os.replace(tmp, path)
        fpgeom._cache.pop("easyeda:" + name, None)
        g = fpgeom.footprint("easyeda:" + name)
        x0, y0 = min(g.box[0], g.pad_box[0]) - 0.1, min(g.box[1], g.pad_box[1]) - 0.1
        x1, y1 = max(g.box[2], g.pad_box[2]) + 0.1, max(g.box[3], g.pad_box[3]) + 0.1
        rect = "\t(fp_rect (start %.2f %.2f) (end %.2f %.2f) (layer F.CrtYd) (width 0.05))\n" % (x0, y0, x1, y1)
        idx = text.rstrip().rfind(")")
        text = text[:idx].rstrip() + "\n" + rect + ")\n"
        loads(text)
        open(path, "w").write(text)
        fpgeom._cache.pop("easyeda:" + name, None)
    print("easyeda footprints tidied")


def main(share):
    # symbols
    out = ["kicad_symbol_lib", ["version", "20220914"], ["generator", "cmdrive"]]
    for lib, names in list(SYMBOLS.items()) + list(SYMBOLS_THT.items()):
        tree = loads(open(os.path.join(share, "symbols", lib + ".kicad_sym")).read())
        have = {s[1]: s for s in findall(tree, "symbol")}
        for n in names:
            if n not in have:
                raise SystemExit("symbol %s:%s not found" % (lib, n))
            sym = have[n]
            if any(isinstance(x, list) and x[0] == "extends" for x in sym):
                raise SystemExit("%s:%s is a derived symbol; pick its base" % (lib, n))
            out.append(sym)
    with open(os.path.join(LIB, "generic.kicad_sym"), "w") as f:
        f.write(dumps(out) + "\n")
    # footprints
    gen = os.path.join(LIB, "generic.pretty")
    os.makedirs(gen, exist_ok=True)
    for lib, names in FOOTPRINTS.items():
        for n in names:
            shutil.copy(os.path.join(share, "footprints", lib + ".pretty", n + ".kicad_mod"), gen)
    loc = os.path.join(LIB, "local.pretty")
    os.makedirs(loc, exist_ok=True)
    for name, text in [
        ("WirePad_D3.2mm_OD7mm", wire_pad("WirePad_D3.2mm_OD7mm", 3.2, 7.0, "10-12 AWG")),
        ("WirePad_D2.2mm_OD5mm", wire_pad("WirePad_D2.2mm_OD5mm", 2.2, 5.0, "14-16 AWG")),
        ("SenseTap", sense_tap("SenseTap")),
        ("JumperPads", jumper_pads("JumperPads")),
    ]:
        loads(text)  # syntax check
        with open(os.path.join(loc, name + ".kicad_mod"), "w") as f:
            f.write(text)
    print("libraries written to", LIB)


if __name__ == "__main__":
    if sys.argv[1] == "fix-easyeda":
        fix_easyeda_footprints()
    else:
        main(sys.argv[1])
