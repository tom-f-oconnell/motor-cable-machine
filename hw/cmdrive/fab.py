"""Manufacturing files for JLCPCB from the finished board.

  gerbers/ + drill files   -> cmdrive_gerbers.zip   (upload as the PCB)
  cmdrive_bom.csv          -> assembly BOM (Comment, Designator, Footprint, LCSC Part #)
  cmdrive_cpl.csv          -> placement (Designator, Mid X, Mid Y, Layer, Rotation)
  cmdrive_hand_parts.csv   -> what you buy and solder yourself

usage: python -m cmdrive.fab <board.kicad_pcb> <outdir>     (needs KICAD_CLI in the environment)
"""

import csv
import os
import shutil
import subprocess
import sys
import zipfile

from . import circuit as circuit_mod

GERBER_LAYERS = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts"


def kicad_cli(*args):
    cli = os.environ.get("KICAD_CLI", "kicad-cli")
    subprocess.run([cli] + list(args), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def export(board, outdir):
    os.makedirs(outdir, exist_ok=True)
    gdir = os.path.join(outdir, "gerbers")
    shutil.rmtree(gdir, ignore_errors=True)
    os.makedirs(gdir)
    kicad_cli("pcb", "export", "gerbers", "--output", gdir + "/", "--layers", GERBER_LAYERS, "--no-x2",
              "--subtract-soldermask", board)
    kicad_cli("pcb", "export", "drill", "--output", gdir + "/", "--format", "excellon", "--drill-origin",
              "absolute", "--excellon-units", "mm", "--excellon-zeros-format", "decimal", "--excellon-separate-th",
              board)
    name = "cmdrive"
    zpath = os.path.join(outdir, name + "_gerbers.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for fn in sorted(os.listdir(gdir)):
            if fn.endswith(".gbrjob"):
                continue
            z.write(os.path.join(gdir, fn), fn)
    pos = os.path.join(outdir, "_pos.csv")
    kicad_cli("pcb", "export", "pos", "--output", pos, "--format", "csv", "--units", "mm", "--side", "front", board)
    c = circuit_mod.build()
    write_cpl(c, pos, os.path.join(outdir, name + "_cpl.csv"))
    os.remove(pos)
    write_bom(c, os.path.join(outdir, name + "_bom.csv"), os.path.join(outdir, name + "_hand_parts.csv"))
    return zpath


def assembled(part):
    return part.type.jlc in ("basic", "pref", "ext") and not part.dnp


def write_cpl(c, kicad_pos, path):
    rows = []
    with open(kicad_pos, newline="") as f:
        for row in csv.DictReader(f):
            ref = row["Ref"]
            part = c.parts.get(ref)
            if part is None or not assembled(part):
                continue
            rows.append((ref, float(row["PosX"]), float(row["PosY"]), float(row["Rot"])))
    missing = sorted(r for r, p in c.parts.items() if assembled(p) and r not in {x[0] for x in rows})
    if missing:
        raise SystemExit("no position for: " + ", ".join(missing))
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for ref, x, y, rot in sorted(rows):
            # KiCad's position file has Y up; JLCPCB matches it against the gerbers the same way
            w.writerow([ref, "%.4fmm" % x, "%.4fmm" % y, "Top", "%g" % (rot % 360)])


def write_bom(c, path, hand_path):
    with open(path, "w", newline="") as f, open(hand_path, "w", newline="") as fh:
        w = csv.writer(f)
        wh = csv.writer(fh)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        wh.writerow(["Part", "Designators", "Qty", "LCSC Part #", "Description"])
        for ptype, refs in c.bom().items():
            comment = ptype.value or ptype.mpn or ptype.key
            if ptype.jlc == "hand":
                wh.writerow([ptype.mpn or comment, " ".join(refs), len(refs), ptype.lcsc or "", ptype.desc])
            else:
                w.writerow([comment if not ptype.mpn or ptype.prefix in ("R", "C") else ptype.mpn, ",".join(refs),
                            ptype.footprint.split(":", 1)[1], ptype.lcsc])


if __name__ == "__main__":
    print(export(sys.argv[1], sys.argv[2]))
