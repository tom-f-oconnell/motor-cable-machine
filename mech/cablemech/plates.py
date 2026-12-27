"""Print plates for the printed parts: the jigs on one, the rack pads on another, each half of the
enclosure's cover on its own, the enclosure's small parts together, and the encoder drive's parts.

Every part lies the way it prints (flat, lips up; the cover front down).  Parts go in rows across
the bed.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from build123d import Pos, Rot
from cad_build import threemf

from . import assembly as A
from .params import Params

MARGIN = 5.0     # kept clear along the edges of the bed
GAP = 6.0        # between parts

PLATES = (
    ("jigs", "jigs for marking out the steel", {"jig_plate": 1, "jig_bar": 1, "jig_foot": 1, "gauge_slot": 1}),
    ("rack_pads", "pads for the rack clamp", {"rack_pad": 4}),
    ("cover_lower", "lower half of the enclosure's cover, front down", {"cover_lower": 1}),
    ("cover_upper", "upper half of the enclosure's cover, front down", {"cover_upper": 1}),
    ("enclosure_parts", "board tray, joint block and its cap, wall spacers", {"board_tray": 1, "joint_block": 1, "joint_cap": 1, "wall_spacer": 4}),
    ("encoder", "the encoder drive: two pulleys, bearing housing, magnet cup, three spacers", {name: 1 for name in A.ENCODER}),
)
SETTINGS = {"layer_height": "0.2", "perimeters": "3", "fill_density": "25%"}


@dataclass
class Slot:
    name: str
    x: float       # lower left corner of the part on the bed
    y: float
    turned: bool   # turned 90 degrees about the vertical axis


@dataclass
class Plate:
    stem: str
    title: str
    slots: list[Slot]


def _size(p: Params, name: str, turned: bool) -> tuple[float, float]:
    bb = A.part(p, name).bounding_box()
    return (bb.size.Y, bb.size.X) if turned else (bb.size.X, bb.size.Y)


def plates(p: Params) -> list[Plate]:
    """Lay the parts out; raises ValueError if a plate does not fit the bed."""
    out = []
    for stem, title, counts in PLATES:
        names = [n for n, k in counts.items() for _ in range(k)]
        # long side across the bed, deepest rows first
        sized = []
        for n in names:
            w, d = _size(p, n, False)
            turned = d > w and d <= p.printer.bed_x - 2 * MARGIN
            sized.append((n, turned, *_size(p, n, turned)))
        sized.sort(key=lambda s: -s[3])
        slots, x, y, row = [], MARGIN, MARGIN, 0.0
        for n, turned, w, d in sized:
            if x + w > p.printer.bed_x - MARGIN and x > MARGIN:
                x, y, row = MARGIN, y + row + GAP, 0.0
            if x + w > p.printer.bed_x - MARGIN or y + d > p.printer.bed_y - MARGIN:
                raise ValueError(f"plate '{stem}' does not fit a {p.printer.bed_x:g} x {p.printer.bed_y:g} mm bed")
            slots.append(Slot(n, x, y, turned))
            x, row = x + w + GAP, max(row, d)
        out.append(Plate(stem, title, slots))
    return out


def posed(p: Params, slot: Slot):
    """The part of a slot where it lies on the bed."""
    shape = A.part(p, slot.name)
    if slot.turned:
        shape = Rot(0, 0, 90) * shape
    bb = shape.bounding_box()
    return Pos(slot.x - bb.min.X, slot.y - bb.min.Y, -bb.min.Z) * shape


def placed(p: Params, plate: Plate) -> list[A.Placed]:
    return [A.Placed(s.name, posed(p, s), "print") for s in plate.slots]


def write(p: Params, pls: list[Plate], meshes: dict, folder: Path) -> list[Path]:
    """One 3MF per plate, from the meshes that were written as STL (``meshes[name] = (vertices, triangles)``)."""
    import numpy as np

    made = []
    for pl in pls:
        objects: dict[tuple[str, bool], threemf.PlateObject] = {}
        for s in pl.slots:
            v, t = meshes[s.name]
            if s.turned:
                v = np.stack([-v[:, 1], v[:, 0], v[:, 2]], axis=1)
            lo = v.min(axis=0)
            key = (s.name, s.turned)
            if key not in objects:
                objects[key] = threemf.PlateObject(s.name, v - lo, t, [], dict(SETTINGS))
            objects[key].positions.append((s.x, s.y))
        made.append(threemf.write(folder / f"{pl.stem}.3mf", list(objects.values())))
    return made
