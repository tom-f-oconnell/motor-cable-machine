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
from . import enclosure as E
from . import encoder as N
from . import layout as LY
from .params import Params, load

STEEL_NOTE = {
    "side_plate": "flat bar; or laser cut from steel/side_plate.dxf",
    "foot": "angle",
    "rack_rail": "flat bar; or laser cut from steel/rack_rail.dxf",
    "rack_back_bar": "flat bar; or laser cut from steel/rack_back_bar.dxf",
}
ENCLOSURE_NOTE = {
    "enclosure_plate": "laser cut from aluminium/enclosure_plate.dxf, threads cut afterwards; or sawn and drilled from the table of holes",
    "controller_bar": "from the same sheet (aluminium/controller_bar.dxf); or any 3 to 5 mm aluminium flat",
    "cover_lower": "printed front down, no support: PETG at least, a flame-retardant grade for preference",
    "cover_upper": "printed front down, no support: over the brake resistor, so the more heat-resistant the better",
    "board_tray": "printed: holds the clamp board off the plate",
    "joint_block": "printed: holds the four lever connectors",
    "joint_cap": "printed: screwed down over the joint block",
    "wall_spacer": "printed: only for mounting on a wall",
}


def export_parts(p: Params, out: Path, step: bool, log=print) -> tuple[list[dict], dict]:
    """Write each made part as STEP, the printed ones and the drum also as STL.  Returns the rows of
    the parts table and the STL meshes of the printed parts."""
    rows, meshes = [], {}
    for name, qty in A.QUANTITY.items():
        t0 = time.time()
        shape = A.part(p, name)
        folder = out if name == "drum" else out / ("print" if name in A.PRINTED else "aluminium" if name in A.ALUMINIUM else "steel")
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
        elif name in ENCLOSURE_NOTE:
            how = ENCLOSURE_NOTE[name]
        elif name in N.NOTES:
            how = "printed, PETG or ASA: " + N.NOTES[name]
        elif name in A.PRINTED:
            how = "printed: " + (jigs.NOTES[name] if name in jigs.NOTES else "between the clamp bars and the rack's paint")
        else:
            how = STEEL_NOTE[name]
        rows.append({"name": name, "qty": qty, "files": files, "folder": folder.relative_to(out).as_posix(), "size": size, "volume": shape.volume / 1000.0, "how": how})
        log(f"  {name:14s} {size[0]:6.1f} x {size[1]:5.1f} x {size[2]:5.1f} mm   ({time.time() - t0:.1f} s)")
    return rows, meshes


def export_assemblies(p: Params, out: Path, log=print) -> None:
    """The whole thing as one STEP file per base, to look at in a CAD program (the wound cord left out)."""
    for name, group in (("assembly_floor", A.floor_group(p)), ("assembly_rack", A.upright_pose(A.rack_group(p))),
                        ("assembly_enclosure", [q for q in A.enclosure_rack_group(p) if not A.is_wire(q)]),
                        ("assembly_encoder", A.with_encoder(A.floor_group(p), p))):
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
        "# Build report: drum, motor mounts, electronics enclosure and encoder drive",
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
    def part_rows(group):
        got = []
        for r in rows:
            if ("enclosure" if r["name"] in A.ENCLOSURE else "encoder" if r["name"] in A.ENCODER else "main") != group:
                continue
            files = ", ".join(f"`{r['folder'] + '/' if r['folder'] != '.' else ''}{f}`" for f in r["files"])
            extra = ""
            for kind in ("steel", "aluminium"):
                if r["name"] in drawings.sketches(p, kind):
                    extra = f", `{kind}/{r['name']}.dxf`, `{kind}/{r['name']}.svg`"
            sx, sy, sz = r["size"]
            got.append(f"| {r['name']} | {r['qty']} | {files}{extra} | {sx:.1f} x {sy:.1f} x {sz:.1f} | {r['how']} |")
        return got

    lines += part_rows("main")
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
    lines += enclosure_report(p, part_rows("enclosure"))
    lines += encoder_report(p, part_rows("encoder"))
    if results:
        failed = [r for r in results if not r.ok]
        lines += ["", "## Checks", "", f"{len(results) - len(failed)} of {len(results)} passed.", "", "```"]
        lines += [r.line() for r in results]
        lines += ["```"]
    lines.append("")
    path = out / name
    path.write_text("\n".join(lines))
    return path


def enclosure_report(p: Params, part_lines: list[str]) -> list[str]:
    """The report's section on the electronics enclosure."""
    P, e = E.plan(p), p.enclosure
    h = E.heat(p)
    lines = ["", "## Electronics enclosure", ""]
    lines += [f"- {s}" for s in E.facts(p)]
    lines += ["", "| Part | Qty | Files | Size | Made from |", "|---|---|---|---|---|"] + part_lines
    lines += ["", "`print/cover_lower.3mf`, `print/cover_upper.3mf` and `print/enclosure_parts.3mf` are the printed parts on the bed.",
              "`assembly_enclosure.step` is the enclosure on a rack upright with stand-ins for the electronics (no wires).",
              "", "### Holes in the plate", "",
              "Positions are x, y from the plate's lower left corner as you face it, in millimetres.  Threaded holes are drawn in the DXF as their tap drills:",
              f"{E.TAP['M3']:g} for M3, {E.TAP['M4']:g} for M4, {E.TAP['M5']:g} for M5.", "",
              "| For | Holes | Size | Positions | What goes in |", "|---|---|---|---|---|"]
    lines += [f"| {what} | {n} | {size} | {where} | {screw} |" for what, n, size, where, screw in E.hole_table(p)]
    lines += ["", "### Which controllers fit", "", "| Controller | Case | As the parameters stand |", "|---|---|---|"]
    for name, size in E.CONTROLLERS.items():
        why = E.controller_fit(p, size)
        lines.append(f"| {name} | {size[0]:g} x {size[1]:g} x {size[2]:g} | {'fits' if not why else 'does not fit: ' + '; '.join(why)} |")
    lo, hi = E.cover_box(p)[0], E.cover_box(p)[1]
    lines += ["", f"Any controller with a flat base up to {P.block_y0 - e.lead_room - P.ctrl_y0:g} x {e.lane - 22:g} x {e.height - 13:g} mm goes in once its size is set "
              f"in `[controller]`; a wider lane makes the cover wider than its {hi - lo:g} mm.",
              "", "### Heat", "",
              "Hand estimates, not measurements: still air, a bare plate, and the powers below, which are guesses at how the machine is used.", "",
              f"- The plate weighs {h.plate_mass:.2f} kg and takes {h.capacity:.0f} J to warm by 1 K.",
              f"- On spacers on a wall it sheds about {h.to_air_wall:.2f} W per kelvin; clamped to a steel upright, which carries heat away both ways, about {h.to_air_rack:.2f}.",
              f"- An ordinary session ({E.AVERAGE_ORDINARY:g} W into the plate on average, {E.SESSION / 60:g} min) warms it about {h.rise('wall', E.AVERAGE_ORDINARY):.0f} K "
              f"on a wall and {h.rise('rack', E.AVERAGE_ORDINARY):.0f} K on a rack.",
              f"- Every set fast and near the largest force ({E.AVERAGE_HARD:g} W average): about {h.rise('wall', E.AVERAGE_HARD):.0f} K on a wall, which from "
              f"{E.ROOM:g} C reaches the thermostat's 80 C, and {h.rise('rack', E.AVERAGE_HARD):.0f} K on a rack.  The thermostat then removes mains, which is its job.",
              f"- One such set ({E.SET_HARD / 1000:g} kJ) warms the whole plate by {E.SET_HARD / h.capacity:.0f} K; under the brake resistor it is warmer by about "
              f"{h.spread:.2f} K per watt while the set lasts.",
              f"- Kept {E.RISE_LIMIT + 10:g} K above the room, the plate sheds {h.steady('wall', E.RISE_LIMIT + 10):.0f} W for good on a wall and "
              f"{h.steady('rack', E.RISE_LIMIT + 10):.0f} W on a rack.",
              "", "### Things to buy for the enclosure", "", "| Item | Qty | For |", "|---|---|---|"]
    lines += [f"| {material} | 1 | {pieces} |" for material, pieces in bom.sheet(p)]
    lines += [f"| {item} | {qty} | {what} |" for item, qty, what in bom.hardware_enclosure(p)]
    lines += ["", "On a rack:", "", "| Item | Qty | For |", "|---|---|---|"]
    lines += [f"| {item} | {qty} | {what} |" for item, qty, what in bom.hardware_enclosure_rack(p)]
    lines += ["", f"The two extra back bars take another {2 * (LY.layout(p).back_bar_length + bom.SAW):.0f} mm of the flat bar."]
    lines += ["", "On a wall:", "", "| Item | Qty | For |", "|---|---|---|"]
    lines += [f"| {item} | {qty} | {what} |" for item, qty, what in bom.hardware_enclosure_wall(p)]
    return lines


def encoder_report(p: Params, part_lines: list[str]) -> list[str]:
    """The report's section on the optional encoder drive."""
    lines = ["", "## Encoder drive (optional)", ""]
    lines += [f"- {s}" for s in N.facts(p)]
    lines += ["", "| Part | Qty | Files | Size | Made from |", "|---|---|---|---|---|"] + part_lines
    lines += ["", "`print/encoder.3mf` is these parts on the bed; print a few more of the three spacers than you need.",
              "`assembly_encoder.step` is the cradle on a floor with the drive in place.",
              "`steel/side_plate_encoder.dxf` is a side plate with the three extra holes, to have cut in place of one `side_plate`.",
              "", "### Extra holes in one side plate", ""]
    lines += [f"- {s}" for s in N.plate_features(p)]
    lines += ["", "### Things to buy for the encoder drive", "", "| Item | Qty | For | Where |", "|---|---|---|---|"]
    lines += [f"| {item} | {qty} | {what} | {N.where_to_buy(item)} |" for item, qty, what in bom.hardware_encoder(p)]
    return lines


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
    print(f"Drum {p.drum.root_diameter:g} mm, {L.drum_length:.1f} mm long, {p.cord.travel:g} mm of cord; "
          f"enclosure {E.plate(p).size[0]:g} x {E.plate(p).size[1]:g} mm -> {out}/")
    print("Parts:")
    rows, meshes = export_parts(p, out, step=not args.no_step)
    print("Drawings:")
    for path in drawings.write(p, out / "steel") + drawings.write(p, out / "aluminium", "aluminium"):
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
        results = verify.run(p, drawings_folder=out / "steel", aluminium_folder=out / "aluminium", log=lambda s: print("  " + s))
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
