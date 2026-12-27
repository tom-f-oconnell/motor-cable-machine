"""Outlines of the flat parts, for a laser or waterjet cutter: DXF and SVG, full size, in millimetres.

Each drawing has the part's lower left corner at (0, 0) and holds nothing but lines to cut along:
the outline and the holes, as true lines, arcs and circles.  Holes are drawn at their nominal size.
Holes that get a thread are drawn as their tap drill: the keeper hole of the side plate and the
two for the encoder's housing (5 mm for M6), and in the enclosure's plate 2.5 mm for M3, 3.3 mm for M4 and 4.2 mm for M5.

The steel outlines are what the printed jigs mark when the parts are made by hand.  The two
aluminium parts of the enclosure are kept apart (``kind="aluminium"``): another material, and
usually another order.
"""

from __future__ import annotations

from pathlib import Path

from build123d import Circle, ExportDXF, ExportSVG, Pos, Rectangle, Unit
from build123d.exporters import ColorIndex
from cad_build.flat import Flat

from . import cradle, encoder, enclosure, layout as LY, rack
from .params import Params


def flat_sketch(f: Flat):
    """A cad-build ``Flat`` as a sketch with its lower left corner at the origin."""
    w, d = f.size
    sk = Pos(w / 2, d / 2) * Rectangle(w, d)
    sk -= [Pos(x - f.x0, y - f.y0) * Circle(dia / 2) for x, y, dia in f.holes]
    return sk


def sketches(p: Params, kind: str = "steel") -> dict:
    """name -> (sketch, thickness, what it is cut from, how many), for the steel or the aluminium parts."""
    if kind == "aluminium":
        t = p.enclosure.plate_thickness
        stock = f"{t:g} mm ({t / 25.4:.3g} in) aluminium 6061"
        return {
            "enclosure_plate": (flat_sketch(enclosure.plate(p)), t, stock, 1),
            "controller_bar": (flat_sketch(enclosure.bar(p)), t, stock, 1),
        }
    k = p.cradle
    t = k.plate_thickness
    stock = f"{t:g} mm ({t / 25.4:.3g} in) mild steel, A36 or 1018"
    return {
        "side_plate": (Pos(k.plate_width / 2, 0) * cradle.plate_sketch(p), t, stock, 2),
        # in place of one side_plate, for the optional encoder drive: three more holes
        "side_plate_encoder": (Pos(k.plate_width / 2, 0) * encoder.plate_sketch(p), t, stock, 1),
        "rack_rail": (flat_sketch(rack.rail(p)), t, stock, 2),
        "rack_back_bar": (flat_sketch(rack.back_bar(p)), t, stock, 2),
    }


def write(p: Params, folder: Path, kind: str = "steel") -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    made = []
    for name, (sk, _, _, _) in sketches(p, kind).items():
        dxf = ExportDXF(unit=Unit.MM)
        dxf.add_layer("cut", color=ColorIndex.RED)
        dxf.add_shape(sk, layer="cut")
        dxf.write(str(folder / f"{name}.dxf"))
        svg = ExportSVG(unit=Unit.MM, margin=1.0)
        svg.add_layer("cut", line_color="red", line_weight=0.1)
        svg.add_shape(sk, layer="cut")
        svg.write(str(folder / f"{name}.svg"))
        made += [folder / f"{name}.dxf", folder / f"{name}.svg"]
    return made


def read_back(path: Path) -> dict:
    """What a DXF holds: counts of each kind of entity, and the box around them."""
    import ezdxf
    from ezdxf import bbox

    doc = ezdxf.readfile(str(path))
    msp = doc.modelspace()
    kinds: dict[str, int] = {}
    for e in msp:
        kinds[e.dxftype()] = kinds.get(e.dxftype(), 0) + 1
    box = bbox.extents(msp)
    return {"kinds": kinds, "size": (box.extmax.x - box.extmin.x, box.extmax.y - box.extmin.y), "units": doc.header.get("$INSUNITS")}


def plate_edge_distances(p: Params) -> dict[str, float]:
    """Steel left between each hole of the side plate and the nearest edge or opening."""
    L, k = LY.layout(p), p.cradle
    w, h = k.plate_width, L.plate_height
    jx = k.joint_spacing / 2
    return {
        "bolt hole to the side edge": w / 2 - jx - LY.JOINT_HOLE / 2,
        "bolt hole to the bottom edge": k.joint_height - LY.JOINT_HOLE / 2,
        "keeper hole to the slot": L.keeper_x - LY.KEEPER_TAP_DRILL / 2 - L.slot_width / 2,
        "keeper hole to the top edge": h - L.keeper_z - LY.KEEPER_TAP_DRILL / 2,
        "slot to the side edge": w / 2 - L.slot_width / 2,
    }
