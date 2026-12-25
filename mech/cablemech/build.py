"""Command line: build every part, check the design, write drawings, print plates, pictures and a report.

    python -m cablemech.build                              # uses params.toml
    python -m cablemech.build --set cord.travel=1750       # another value, without editing the file
    python -m cablemech.build --no-previews                # a minute quicker
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from build123d import Compound, export_step
from cad_build import checks

from . import assembly as A
from . import bom, cradle, drawings, jigs, loads, pictures, plates, rack, verify
from . import drum as D
from . import layout as LY
from .params import Params, load

STEEL_NOTE = {
    "side_plate": "flat bar; or laser cut from steel/side_plate.dxf",
    "foot": "angle",
    "rack_rail": "flat bar; or laser cut from steel/rack_rail.dxf",
    "rack_back_bar": "flat bar; or laser cut from steel/rack_back_bar.dxf",
}


def export_parts(p: Params, out: Path, step: bool, log=print) -> tuple[list[dict], dict]:
    """Write each made part as STEP, the printed ones and the drum also as STL.  Returns the rows of
    the parts table and the STL meshes of the printed parts."""
    rows, meshes = [], {}
    for name, qty in A.QUANTITY.items():
        t0 = time.time()
        shape = A.part(p, name)
        folder = out if name == "drum" else out / ("print" if name in A.PRINTED else "steel")
        folder.mkdir(parents=True, exist_ok=True)
        files = []
        if name in A.PRINTED or name == "drum":
            v, t = checks.print_mesh(shape, 0.02 if name == "drum" else 0.01)
            checks.write_stl(folder / f"{name}.stl", v, t, header="cablemech binary STL")
            files.append(f"{name}.stl")
            if name in A.PRINTED:
                meshes[name] = (v, t)
        if step and name not in A.PRINTED:
            export_step(shape, str(folder / f"{name}.step"))
            files.insert(0, f"{name}.step")
        bb = shape.bounding_box()
        size = sorted((bb.size.X, bb.size.Y, bb.size.Z), reverse=True)
        if name == "drum":
            how = "turned and milled aluminium 6061-T6 (or printed nylon for lower forces)"
        elif name in A.PRINTED:
            how = "printed: " + (jigs.NOTES[name] if name in jigs.NOTES else "between the clamp bars and the rack's paint")
        else:
            how = STEEL_NOTE[name]
        rows.append({"name": name, "qty": qty, "files": files, "folder": folder.relative_to(out).as_posix(), "size": size, "volume": shape.volume / 1000.0, "how": how})
        log(f"  {name:14s} {size[0]:6.1f} x {size[1]:5.1f} x {size[2]:5.1f} mm   ({time.time() - t0:.1f} s)")
    return rows, meshes


def export_assemblies(p: Params, out: Path, log=print) -> None:
    """The whole thing as one STEP file per base, to look at in a CAD program (the wound cord left out)."""
    for name, group in (("assembly_floor", A.floor_group(p)), ("assembly_rack", A.upright_pose(A.rack_group(p)))):
        solids = []
        for q in group:
            if q.name == "cord_wound":
                continue
            q.shape.label = q.name
            solids.append(q.shape)
        export_step(Compound(children=solids, label=name), str(out / f"{name}.step"))
        log(f"  {name}.step")


# ----------------------------------------------------------------------
def write_report(p: Params, out: Path, rows, results, name: str = "report.md") -> Path:
    L, k, m, d = LY.layout(p), p.cradle, p.motor, p.drum
    lines = [
        "# Build report: drum and motor mounts",
        "",
        "Made by `python -m cablemech.build`.  Lengths in millimetres.  Nothing in it has been built or measured: the motor's sizes are the",
        "`[motor]` values in `params.toml`, and the load figures are hand calculations.",
        "",
        "## Does it fit your motor?",
        "",
        "Along the axle on the drum side, from the shoulder a freewheel screws up against:",
        "",
        "| Piece | Length | Ends at |",
        "|---|---|---|",
        f"| gap to the drum | {d.gap_motor:g} | {d.gap_motor:g} |",
        f"| drum | {L.drum_length:.2f} | {d.gap_motor + L.drum_length:.2f} |",
        f"| gap to the side plate | {L.gap_plate:.2f} | {m.seat_to_locknut + L.spacer:.2f} |",
        f"| side plate | {k.plate_thickness:g} | {m.seat_to_locknut + L.spacer + k.plate_thickness:.2f} |",
        f"| washer | {k.axle_washer:g} | {m.seat_to_locknut + L.spacer + k.plate_thickness + k.axle_washer:.2f} |",
        f"| axle nut, at least | {k.nut_engagement_min:g} | {m.seat_to_locknut + L.spacer + k.plate_thickness + k.axle_washer + k.nut_engagement_min:.2f} |",
        "",
        f"The axle is taken to end {LY.room(p):g} from the shoulder ({m.seat_to_locknut:g} to the locknut face and {m.stickout_drum_side:g} beyond it).  "
        f"The side plate sits on {L.spacer_washers} washers ({L.spacer:g}) stacked on the locknut, inside the drum's bore.",
        "",
        f"The drum holds {p.cord.dead_wraps:g} dead wraps and {p.cord.travel:g} of cord in {L.wraps:.2f} turns.  How much cord fits depends on that one length:",
        "",
        "| Shoulder to the end of the axle | Longest travel that fits |",
        "|---|---|",
    ]
    for room in range(55, 86, 5):
        lines.append(f"| {room} | {LY.longest_travel(p, float(room)):.0f} |")
    lines += [
        "",
        "## Parts to make",
        "",
        "| Part | Qty | Files | Size | Made from |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        files = ", ".join(f"`{r['folder'] + '/' if r['folder'] != '.' else ''}{f}`" for f in r["files"])
        extra = ""
        if r["name"] in drawings.sketches(p):
            extra = f", `steel/{r['name']}.dxf`, `steel/{r['name']}.svg`"
        sx, sy, sz = r["size"]
        lines.append(f"| {r['name']} | {r['qty']} | {files}{extra} | {sx:.1f} x {sy:.1f} x {sz:.1f} | {r['how']} |")
    lines += ["", "`print/jigs.3mf` and `print/rack_pads.3mf` are the printed parts laid out on the bed for PrusaSlicer.",
              "`assembly_floor.step` and `assembly_rack.step` are everything in place, with stand-ins for the bought parts.",
              "", "### Drum", ""]
    lines += [f"- {s}" for s in D.facts(p)]
    for title, feats in (("Side plate", cradle.plate_features(p)), ("Foot", cradle.foot_features(p)), ("Rack rail", rack.rail_features(p)), ("Rack back bar", rack.back_bar_features(p))):
        lines += ["", f"### {title}", ""] + [f"- {s}" for s in feats]
    lines += ["", "## Things to buy", "", "| Item | Qty | For |", "|---|---|---|"]
    for item, qty, what in bom.hardware(p):
        lines.append(f"| {item} | {qty} | {what} |")
    lines += ["", "For a wooden floor:", "", "| Item | Qty | For |", "|---|---|---|"]
    lines += [f"| {item} | {qty} | {what} |" for item, qty, what in bom.hardware_floor(p)]
    lines += ["", "For a rack:", "", "| Item | Qty | For |", "|---|---|---|"]
    lines += [f"| {item} | {qty} | {what} |" for item, qty, what in bom.hardware_rack(p)]
    lines += ["", "Steel (the lengths include the rack clamp, and 3 mm for each saw cut):", "", "| Section | Length | Cut into |", "|---|---|---|"]
    lines += [f"| {section} | {length:.0f} | {cut} |" for section, length, cut in bom.stock(p)]
    only = bom.stock(p, rack=False)[0]
    lines += ["", f"Without the rack clamp the flat bar needed is {only[1]:.0f} mm."]
    lines += ["", "## Loads", ""] + loads.report(p)
    if results:
        failed = [r for r in results if not r.ok]
        lines += ["", "## Checks", "", f"{len(results) - len(failed)} of {len(results)} passed.", "", "```"]
        lines += [r.line() for r in results]
        lines += ["```"]
    lines.append("")
    path = out / name
    path.write_text("\n".join(lines))
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="cablemech.build", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--params", default="params.toml", help="parameter file (default: params.toml)")
    ap.add_argument("--set", action="append", default=[], metavar="SECTION.KEY=VALUE", help="override one parameter (repeatable)")
    ap.add_argument("--out", default="out", help="output folder (default: out)")
    ap.add_argument("--no-step", action="store_true", help="skip the STEP files")
    ap.add_argument("--no-previews", action="store_true", help="skip the pictures")
    ap.add_argument("--no-checks", action="store_true", help="skip the design checks")
    args = ap.parse_args(argv)

    params_file = Path(args.params)
    try:
        p: Params = load(params_file if params_file.exists() else None, args.set)
        L = LY.layout(p)
    except (ValueError, KeyError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 2

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    print(f"Drum {p.drum.root_diameter:g} mm, {L.drum_length:.1f} mm long, {p.cord.travel:g} mm of cord -> {out}/")
    print("Parts:")
    rows, meshes = export_parts(p, out, step=not args.no_step)
    print("Drawings:")
    for path in drawings.write(p, out / "steel"):
        print(f"  {path.relative_to(out)}")
    print("Print plates:")
    for path in plates.write(p, plates.plates(p), meshes, out / "print"):
        print(f"  {path.relative_to(out)}")
    if not args.no_step:
        print("Assemblies:")
        export_assemblies(p, out)
    results = []
    if not args.no_checks:
        print("Checks:")
        results = verify.run(p, drawings_folder=out / "steel", log=lambda s: print("  " + s))
    if not args.no_previews:
        print("Pictures:")
        pictures.draw(p, out)
    report = write_report(p, out, rows, results)
    failed = [r for r in results if not r.ok]
    print(f"Report: {report}   ({time.time() - t0:.0f} s)")
    if failed:
        print(f"{len(failed)} check(s) FAILED", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
